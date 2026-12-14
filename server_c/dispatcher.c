#include "dispatcher.h"
#include "codec.h"
#include "db.h"
#include "room.h"
#include "lib/cJSON.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static bool is_admin(const ClientSession *session) {
    return session && session->is_authenticated && strcasecmp(session->user.role, "ADMIN") == 0;
}

static bool is_teacher_or_admin(const ClientSession *session) {
    return session && session->is_authenticated &&
           (strcasecmp(session->user.role, "ADMIN") == 0 || strcasecmp(session->user.role, "TEACHER") == 0);
}

static void handle_ping(ClientSession *session) {
    send_ok(session->socket_fd, OP_PONG, "{\"message\":\"PONG\"}");
}

static void handle_login(ClientSession *session, const char *payload) {
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_LOGIN_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }

    cJSON *user_item = cJSON_GetObjectItem(json, "username");
    cJSON *pass_item = cJSON_GetObjectItem(json, "password");
    if (!user_item || !pass_item || !user_item->valuestring || !pass_item->valuestring) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_LOGIN_RES, STATUS_BAD_REQUEST, "Missing username or password");
        return;
    }

    UserProfile profile;
    if (db_authenticate_user(user_item->valuestring, pass_item->valuestring, &profile)) {
        ClientSession *existing = session_get_by_username(profile.username);
        if (existing && existing->socket_fd != session->socket_fd) {
            cJSON_Delete(json);
            send_error(session->socket_fd, OP_LOGIN_RES, STATUS_CONFLICT, "Account is already logged in on another window!");
            return;
        }
        session_set_user(session->socket_fd, &profile);

        char token[64] = "";
        session_create_token(profile.username, token, sizeof(token));

        char active_room[16] = "";
        bool has_active_room = room_find_active_for_user(profile.username, active_room, sizeof(active_room));

        cJSON *res = cJSON_CreateObject();
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddStringToObject(res, "message", "Authentication successful");
        cJSON_AddStringToObject(res, "token", token);
        cJSON_AddStringToObject(res, "username", profile.username);
        cJSON_AddStringToObject(res, "displayName", profile.display_name);
        cJSON_AddStringToObject(res, "email", profile.email);
        cJSON_AddStringToObject(res, "role", profile.role);
        if (has_active_room) {
            cJSON_AddStringToObject(res, "activeRoomCode", active_room);
        }

        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_LOGIN_RES, res_str);
        free(res_str);
        cJSON_Delete(res);

        db_log_activity(profile.username, "LOGIN", "User logged in via C Server", session->client_ip);
        printf("[AUTH] User '%s' (%s) logged in successfully.\n", profile.username, profile.role);
    } else {
        send_error(session->socket_fd, OP_LOGIN_RES, STATUS_UNAUTHORIZED, "Invalid username or password!");
        printf("[AUTH] Login failed for username: %s\n", user_item->valuestring);
    }
    cJSON_Delete(json);
}

static void handle_register(ClientSession *session, const char *payload) {
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_REGISTER_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }

    cJSON *user_item = cJSON_GetObjectItem(json, "username");
    cJSON *pass_item = cJSON_GetObjectItem(json, "password");
    cJSON *name_item = cJSON_GetObjectItem(json, "displayName");
    cJSON *email_item = cJSON_GetObjectItem(json, "email");

    if (!user_item || !pass_item || !user_item->valuestring || !pass_item->valuestring) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_REGISTER_RES, STATUS_BAD_REQUEST, "Username and password required");
        return;
    }

    char *err = NULL;
    const char *name = (name_item && name_item->valuestring) ? name_item->valuestring : user_item->valuestring;
    const char *email = (email_item && email_item->valuestring) ? email_item->valuestring : "";

    if (db_register_user(user_item->valuestring, pass_item->valuestring, name, email, &err)) {
        cJSON *res = cJSON_CreateObject();
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddStringToObject(res, "message", "User registered successfully");
        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_REGISTER_RES, res_str);
        free(res_str);
        cJSON_Delete(res);

        db_log_activity(user_item->valuestring, "REGISTER", "New user account created", session->client_ip);
        printf("[AUTH] Registered new user '%s'\n", user_item->valuestring);
    } else {
        send_error(session->socket_fd, OP_REGISTER_RES, STATUS_CONFLICT, err ? err : "Registration failed");
        if (err) free(err);
    }
    cJSON_Delete(json);
}

static void handle_logout(ClientSession *session) {
    if (session->is_authenticated) {
        printf("[AUTH] User '%s' logged out.\n", session->user.username);
        db_log_activity(session->user.username, "LOGOUT", "User logged out", session->client_ip);
        session_revoke_token(session->user.username);
    }
    session_set_user(session->socket_fd, NULL);
    send_ok(session->socket_fd, OP_LOGOUT_RES, "{\"success\":true,\"message\":\"Logged out successfully\"}");
}

static void handle_practice_request(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_PRACTICE_RES, STATUS_UNAUTHORIZED, "Login required for practice mode");
        return;
    }

    cJSON *json = cJSON_Parse(payload);
    const char *topic = "ALL";
    const char *diff = "ALL";
    int count = 5;
    int duration_min = 5;

    if (json) {
        cJSON *t = cJSON_GetObjectItem(json, "topic");
        cJSON *d = cJSON_GetObjectItem(json, "difficulty");
        cJSON *c = cJSON_GetObjectItem(json, "questionCount");
        cJSON *dur = cJSON_GetObjectItem(json, "durationMinutes");
        if (t && t->valuestring) topic = t->valuestring;
        if (d && d->valuestring) diff = d->valuestring;
        if (c && c->valueint > 0) count = c->valueint;
        if (dur && dur->valueint > 0) duration_min = dur->valueint;
    }
    if (count > 50) count = 50;

    Question *qs = NULL;
    int fetched = db_get_questions(topic, diff, count, &qs);
    if (fetched > 50) fetched = 50;

    session->practice_question_count = fetched;
    session->practice_start_time = time(NULL);
    session->practice_duration_seconds = duration_min * 60;
    session->has_active_practice = (fetched > 0);
    for (int i = 0; i < fetched; i++) {
        session->practice_question_ids[i] = qs[i].id;
    }

    cJSON *res = cJSON_CreateObject();
    cJSON_AddStringToObject(res, "topic", topic);
    cJSON_AddStringToObject(res, "difficulty", diff);
    cJSON_AddNumberToObject(res, "durationSeconds", duration_min * 60);

    cJSON *q_arr = cJSON_CreateArray();
    for (int i = 0; i < fetched; i++) {
        cJSON *q = cJSON_CreateObject();
        cJSON_AddNumberToObject(q, "id", qs[i].id);
        cJSON_AddNumberToObject(q, "questionNumber", i + 1);
        cJSON_AddStringToObject(q, "content", qs[i].content);
        cJSON_AddStringToObject(q, "optionA", qs[i].option_a);
        cJSON_AddStringToObject(q, "optionB", qs[i].option_b);
        cJSON_AddStringToObject(q, "optionC", qs[i].option_c);
        cJSON_AddStringToObject(q, "optionD", qs[i].option_d);
        cJSON_AddStringToObject(q, "category", qs[i].category);
        cJSON_AddStringToObject(q, "difficulty", qs[i].difficulty);
        cJSON_AddItemToArray(q_arr, q);
    }
    cJSON_AddItemToObject(res, "questions", q_arr);

    char *res_str = cJSON_PrintUnformatted(res);
    send_ok(session->socket_fd, OP_PRACTICE_RES, res_str);
    free(res_str);
    cJSON_Delete(res);
    if (qs) free(qs);
    if (json) cJSON_Delete(json);
}

static void handle_practice_submit(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_PRACTICE_RESULT_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    if (!session->has_active_practice || session->practice_question_count <= 0) {
        send_error(session->socket_fd, OP_PRACTICE_RESULT_RES, STATUS_EXAM_ALREADY_SUBMITTED, "No active practice session or already submitted!");
        return;
    }

    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_PRACTICE_RESULT_RES, STATUS_BAD_REQUEST, "Invalid submission payload");
        return;
    }

    cJSON *answers = cJSON_GetObjectItem(json, "answers");
    cJSON *topic_item = cJSON_GetObjectItem(json, "topic");
    cJSON *diff_item = cJSON_GetObjectItem(json, "difficulty");

    const char *topic = (topic_item && topic_item->valuestring) ? topic_item->valuestring : "General IT";
    const char *diff = (diff_item && diff_item->valuestring) ? diff_item->valuestring : "MEDIUM";

    // Authoritative server-side elapsed time
    int time_spent = (int)(time(NULL) - session->practice_start_time);
    if (time_spent < 0) time_spent = 0;
    if (time_spent > session->practice_duration_seconds) {
        time_spent = session->practice_duration_seconds;
    }

    int total_q = 0;
    int correct_count = 0;
    cJSON *review_arr = cJSON_CreateArray();

    for (int i = 0; i < session->practice_question_count; i++) {
        int q_id = session->practice_question_ids[i];
        char id_key[32];
        snprintf(id_key, sizeof(id_key), "%d", q_id);
        cJSON *ans_node = (answers && cJSON_IsObject(answers)) ? cJSON_GetObjectItem(answers, id_key) : NULL;
        const char *student_choice = (ans_node && ans_node->valuestring) ? ans_node->valuestring : "";

        Question q;
        if (db_get_question_by_id(q_id, &q)) {
            total_q++;
            bool is_correct = (strlen(student_choice) > 0 && strcasecmp(student_choice, q.correct_option) == 0);
            if (is_correct) correct_count++;

            cJSON *rev = cJSON_CreateObject();
            cJSON_AddNumberToObject(rev, "questionId", q.id);
            cJSON_AddNumberToObject(rev, "questionNumber", total_q);
            cJSON_AddStringToObject(rev, "prompt", q.content);
            cJSON_AddStringToObject(rev, "studentChoice", student_choice);
            cJSON_AddStringToObject(rev, "correctChoice", q.correct_option);
            cJSON_AddBoolToObject(rev, "correct", is_correct);
            cJSON_AddStringToObject(rev, "explanation", q.explanation);
            cJSON_AddItemToArray(review_arr, rev);
        }
    }

    // Invalidate practice session to prevent double submission
    session->has_active_practice = false;
    session->practice_question_count = 0;

    double score = (total_q > 0) ? ((double)correct_count / total_q) * 10.0 : 0.0;
    const char *user = session->is_authenticated ? session->user.username : "guest";

    db_save_exam_record(user, "SOLO_PRACTICE", "Solo Practice Exam", "", topic, diff, score, correct_count, total_q, time_spent);

    cJSON *res = cJSON_CreateObject();
    cJSON_AddStringToObject(res, "testType", "SOLO_PRACTICE");
    cJSON_AddStringToObject(res, "title", "Solo Practice Exam");
    cJSON_AddNumberToObject(res, "score", score);
    cJSON_AddNumberToObject(res, "correctCount", correct_count);
    cJSON_AddNumberToObject(res, "totalQuestions", total_q);
    cJSON_AddNumberToObject(res, "timeSpentSeconds", time_spent);
    cJSON_AddItemToObject(res, "reviews", review_arr);

    char *res_str = cJSON_PrintUnformatted(res);
    send_ok(session->socket_fd, OP_PRACTICE_RESULT_RES, res_str);
    free(res_str);
    cJSON_Delete(res);
    cJSON_Delete(json);
}

static void handle_room_list(ClientSession *session) {
    cJSON *list = room_get_list_json();
    char *res_str = cJSON_PrintUnformatted(list);
    send_ok(session->socket_fd, OP_ROOM_LIST_RES, res_str);
    free(res_str);
    cJSON_Delete(list);
}

static void handle_create_room(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_CREATE_ROOM_RES, STATUS_UNAUTHORIZED, "Login required to create room");
        return;
    }
    if (strcasecmp(session->user.role, "TEACHER") != 0 && strcasecmp(session->user.role, "ADMIN") != 0) {
        send_error(session->socket_fd, OP_CREATE_ROOM_RES, STATUS_FORBIDDEN, "Only TEACHER or ADMIN can create exam rooms!");
        return;
    }

    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_CREATE_ROOM_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }

    cJSON *name_item = cJSON_GetObjectItem(json, "roomName");
    cJSON *dur_item = cJSON_GetObjectItem(json, "durationMinutes");
    cJSON *q_item = cJSON_GetObjectItem(json, "questionCount");
    cJSON *topic_item = cJSON_GetObjectItem(json, "topic");
    cJSON *diff_item = cJSON_GetObjectItem(json, "difficulty");
    cJSON *max_item = cJSON_GetObjectItem(json, "maxParticipants");
    cJSON *pass_item = cJSON_GetObjectItem(json, "roomPassword");
    cJSON *scope_item = cJSON_GetObjectItem(json, "questionScope");

    const char *name = (name_item && name_item->valuestring) ? name_item->valuestring : "Exam Room";
    int dur = (dur_item && dur_item->valueint > 0) ? dur_item->valueint : 10;
    int q_cnt = (q_item && q_item->valueint > 0) ? q_item->valueint : 5;
    const char *topic = (topic_item && topic_item->valuestring) ? topic_item->valuestring : "ALL";
    const char *diff = (diff_item && diff_item->valuestring) ? diff_item->valuestring : "ALL";
    int max_p = (max_item && max_item->valueint > 0) ? max_item->valueint : 30;
    const char *pass = (pass_item && pass_item->valuestring && strlen(pass_item->valuestring) > 0) ? pass_item->valuestring : NULL;
    const char *scope = (scope_item && scope_item->valuestring && strcasecmp(scope_item->valuestring, "MINE") == 0) ? "MINE" : "ALL";

    ExamRoom *r = room_create(name, dur, q_cnt, topic, diff, scope, max_p, pass,
                              session->user.username, session->user.display_name, session->user.role, session->socket_fd);

    if (r) {
        session_set_room(session->socket_fd, r->room_code);

        cJSON *res = cJSON_CreateObject();
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddStringToObject(res, "message", "Room created successfully");
        cJSON_AddStringToObject(res, "roomCode", r->room_code);

        cJSON *info = cJSON_CreateObject();
        cJSON_AddStringToObject(info, "roomCode", r->room_code);
        cJSON_AddStringToObject(info, "roomName", r->room_name);
        cJSON_AddStringToObject(info, "hostUsername", r->host_username);
        cJSON_AddStringToObject(info, "hostDisplayName", r->host_display_name);
        cJSON_AddStringToObject(info, "status", r->status);
        cJSON_AddNumberToObject(info, "currentParticipants", r->participant_count);
        cJSON_AddNumberToObject(info, "maxParticipants", r->max_participants);
        cJSON_AddNumberToObject(info, "questionCount", r->question_count);
        cJSON_AddNumberToObject(info, "durationMinutes", r->duration_minutes);
        cJSON_AddStringToObject(info, "topic", r->topic);
        cJSON_AddStringToObject(info, "difficulty", r->difficulty);
        cJSON_AddStringToObject(info, "questionScope", r->question_scope);
        cJSON_AddBoolToObject(info, "hasPassword", strlen(r->room_password) > 0);
        cJSON_AddItemToObject(res, "roomInfo", info);

        cJSON *part_arr = cJSON_CreateArray();
        cJSON *p_obj = cJSON_CreateObject();
        cJSON_AddStringToObject(p_obj, "username", session->user.username);
        cJSON_AddStringToObject(p_obj, "displayName", session->user.display_name);
        cJSON_AddBoolToObject(p_obj, "host", true);
        cJSON_AddBoolToObject(p_obj, "ready", true);
        cJSON_AddBoolToObject(p_obj, "submitted", false);
        cJSON_AddItemToArray(part_arr, p_obj);
        cJSON_AddItemToObject(res, "participants", part_arr);

        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_CREATE_ROOM_RES, res_str);
        free(res_str);
        cJSON_Delete(res);

        db_log_activity(session->user.username, "CREATE_ROOM", r->room_code, session->client_ip);
        printf("[ROOM] Room %s created by %s\n", r->room_code, session->user.username);
    } else {
        send_error(session->socket_fd, OP_CREATE_ROOM_RES, STATUS_SERVER_ERROR, "Cannot create room (limit reached)");
    }
    cJSON_Delete(json);
}

static void handle_join_room(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_JOIN_ROOM_RES, STATUS_UNAUTHORIZED, "Login required to join room");
        return;
    }

    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_JOIN_ROOM_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }

    cJSON *code_item = cJSON_GetObjectItem(json, "roomCode");
    cJSON *pass_item = cJSON_GetObjectItem(json, "password");
    if (!code_item || !code_item->valuestring) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_JOIN_ROOM_RES, STATUS_BAD_REQUEST, "Missing roomCode");
        return;
    }

    const char *code = code_item->valuestring;
    const char *pass = (pass_item && pass_item->valuestring) ? pass_item->valuestring : NULL;

    char *err = NULL;
    if (room_add_participant(code, session->user.username, session->user.display_name, session->user.role, session->socket_fd, pass, &err)) {
        session_set_room(session->socket_fd, code);

        cJSON *res = cJSON_CreateObject();
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddStringToObject(res, "message", "Joined room successfully");
        cJSON_AddStringToObject(res, "roomCode", code);
        cJSON_AddItemToObject(res, "participants", room_get_participants_json(code));

        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_JOIN_ROOM_RES, res_str);
        free(res_str);
        cJSON_Delete(res);

        db_log_activity(session->user.username, "JOIN_ROOM", code, session->client_ip);
        printf("[ROOM] User %s joined room %s\n", session->user.username, code);
    } else {
        send_error(session->socket_fd, OP_JOIN_ROOM_RES, STATUS_BAD_REQUEST, err ? err : "Failed to join room");
        if (err) free(err);
    }
    cJSON_Delete(json);
}

static void handle_toggle_ready(ClientSession *session) {
    if (strlen(session->current_room_code) > 0) {
        room_toggle_ready(session->current_room_code, session->user.username);
        send_ok(session->socket_fd, OP_TOGGLE_READY_RES, "{\"success\":true}");
    } else {
        send_error(session->socket_fd, OP_TOGGLE_READY_RES, STATUS_BAD_REQUEST, "Not currently in a room");
    }
}

static void handle_start_room(ClientSession *session) {
    if (strlen(session->current_room_code) > 0) {
        char *err = NULL;
        if (room_start_exam(session->current_room_code, session->user.username, &err)) {
            send_ok(session->socket_fd, OP_START_ROOM_RES, "{\"success\":true,\"message\":\"Exam started\"}");
            db_log_activity(session->user.username, "START_EXAM", session->current_room_code, session->client_ip);
            printf("[ROOM] Host %s started exam in room %s\n", session->user.username, session->current_room_code);
        } else {
            send_error(session->socket_fd, OP_START_ROOM_RES, STATUS_FORBIDDEN, err ? err : "Cannot start exam");
            if (err) free(err);
        }
    } else {
        send_error(session->socket_fd, OP_START_ROOM_RES, STATUS_BAD_REQUEST, "Not currently in a room");
    }
}

static void handle_leave_room(ClientSession *session) {
    if (strlen(session->current_room_code) > 0) {
        room_remove_participant(session->current_room_code, session->user.username);
        session_set_room(session->socket_fd, NULL);
        send_ok(session->socket_fd, OP_LEAVE_ROOM_RES, "{\"success\":true,\"message\":\"Left room\"}");
    } else {
        send_ok(session->socket_fd, OP_LEAVE_ROOM_RES, "{\"success\":true}");
    }
}

static void handle_host_end_exam(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_HOST_END_EXAM_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }

    char target_room[16] = "";
    if (payload && strlen(payload) > 0) {
        cJSON *json = cJSON_Parse(payload);
        if (json) {
            cJSON *rc = cJSON_GetObjectItem(json, "roomCode");
            if (rc && rc->valuestring && strlen(rc->valuestring) > 0) {
                snprintf(target_room, sizeof(target_room), "%s", rc->valuestring);
            }
            cJSON_Delete(json);
        }
    }
    if (strlen(target_room) == 0 && strlen(session->current_room_code) > 0) {
        snprintf(target_room, sizeof(target_room), "%s", session->current_room_code);
    }
    if (strlen(target_room) == 0) {
        send_error(session->socket_fd, OP_HOST_END_EXAM_RES, STATUS_BAD_REQUEST, "Missing roomCode or not currently in a room");
        return;
    }

    bool adm = is_admin(session);
    char *err = NULL;
    if (room_host_end_exam(target_room, session->user.username, adm, &err)) {
        send_ok(session->socket_fd, OP_HOST_END_EXAM_RES, "{\"success\":true,\"message\":\"Exam ended\"}");
        const char *act = (adm && strcasecmp(target_room, session->current_room_code) != 0) ? "ADMIN_END_EXAM" : "HOST_END_EXAM";
        db_log_activity(session->user.username, act, target_room, session->client_ip);
        printf("[ROOM] %s %s ended exam in room %s\n", adm ? "Admin" : "Host", session->user.username, target_room);
    } else {
        send_error(session->socket_fd, OP_HOST_END_EXAM_RES, STATUS_NOT_HOST, err ? err : "Cannot end exam");
        if (err) free(err);
    }
}

static void handle_submit_answer(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_SUBMIT_ANSWER_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (json) {
        cJSON *q_item = cJSON_GetObjectItem(json, "questionId");
        cJSON *a_item = cJSON_GetObjectItem(json, "selectedOption");
        if (q_item && a_item && a_item->valuestring && strlen(session->current_room_code) > 0) {
            room_record_answer(session->current_room_code, session->user.username, q_item->valueint, a_item->valuestring);
            send_ok(session->socket_fd, OP_SUBMIT_ANSWER_RES, "{\"success\":true}");
        }
        cJSON_Delete(json);
    }
}

static void handle_submit_exam(ClientSession *session, const char *payload) {
    cJSON *json = cJSON_Parse(payload);
    int time_spent = 60;
    bool is_early = true;
    if (json) {
        cJSON *t_item = cJSON_GetObjectItem(json, "timeSpentSeconds");
        cJSON *e_item = cJSON_GetObjectItem(json, "isEarlySubmission");
        if (t_item) time_spent = t_item->valueint;
        if (e_item) is_early = cJSON_IsTrue(e_item);
        cJSON_Delete(json);
    }

    if (strlen(session->current_room_code) > 0) {
        uint16_t grade_status = STATUS_SERVER_ERROR;
        cJSON *graded = room_grade_student(session->current_room_code, session->user.username, time_spent, is_early, &grade_status);
        if (graded) {
            char *res_str = cJSON_PrintUnformatted(graded);
            send_ok(session->socket_fd, OP_EXAM_RESULT_RES, res_str);
            free(res_str);
            cJSON_Delete(graded);
            db_log_activity(session->user.username, "SUBMIT_EXAM", session->current_room_code, session->client_ip);
            printf("[EXAM] User %s submitted exam in room %s\n", session->user.username, session->current_room_code);
        } else if (grade_status == STATUS_EXAM_ALREADY_SUBMITTED) {
            send_error(session->socket_fd, OP_EXAM_RESULT_RES, STATUS_EXAM_ALREADY_SUBMITTED, "Exam already submitted!");
        } else {
            send_error(session->socket_fd, OP_EXAM_RESULT_RES, grade_status, "Grading failed");
        }
    } else {
        send_error(session->socket_fd, OP_EXAM_RESULT_RES, STATUS_BAD_REQUEST, "Not currently in a room");
    }
}

static void handle_cheat_alert(ClientSession *session, const char *payload) {
    if (!session->is_authenticated || strlen(session->current_room_code) == 0) return;
    cJSON *json = cJSON_Parse(payload);
    const char *reason = "WINDOW_FOCUS_LOST";
    if (json) {
        cJSON *r_item = cJSON_GetObjectItem(json, "reason");
        if (r_item && r_item->valuestring && strlen(r_item->valuestring) > 0) {
            reason = r_item->valuestring;
        }
    }
    int auth_count = 0;
    bool auto_submitted = false;
    if (room_record_cheat_alert(session->current_room_code, session->user.username, reason, &auth_count, &auto_submitted)) {
        char details[256];
        snprintf(details, sizeof(details), "Room %s: %s (warning #%d/%d%s)",
                 session->current_room_code, reason, auth_count, MAX_CHEAT_WARNINGS,
                 auto_submitted ? ", AUTO_SUBMITTED" : "");
        db_log_activity(session->user.username, "CHEAT_ALERT", details, session->client_ip);
        printf("[ANTI-CHEAT] %s - %s\n", session->user.username, details);
    }
    if (json) cJSON_Delete(json);
}

static void handle_room_chat(ClientSession *session, const char *payload) {
    if (!session->is_authenticated || strlen(session->current_room_code) == 0) {
        send_error(session->socket_fd, OP_EVENT_ROOM_CHAT, STATUS_BAD_REQUEST, "Not currently in a room");
        return;
    }
    if (!room_is_not_started(session->current_room_code)) {
        send_error(session->socket_fd, OP_EVENT_ROOM_CHAT, STATUS_FORBIDDEN, "Room chat is disabled during an active exam!");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (json) {
        cJSON *msg_item = cJSON_GetObjectItem(json, "message");
        if (msg_item && msg_item->valuestring) {
            cJSON *bcast = cJSON_CreateObject();
            cJSON_AddStringToObject(bcast, "roomCode", session->current_room_code);
            cJSON_AddStringToObject(bcast, "senderUsername", session->user.username);
            cJSON_AddStringToObject(bcast, "senderDisplayName", session->user.display_name);
            cJSON_AddStringToObject(bcast, "message", msg_item->valuestring);
            cJSON_AddNumberToObject(bcast, "timestamp", (double)time(NULL) * 1000);

            char *bcast_str = cJSON_PrintUnformatted(bcast);
            room_broadcast(session->current_room_code, OP_EVENT_ROOM_CHAT, STATUS_OK, bcast_str);
            free(bcast_str);
            cJSON_Delete(bcast);
        }
        cJSON_Delete(json);
    }
}

static void handle_user_history(ClientSession *session) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_USER_HISTORY_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    cJSON *hist = db_get_user_history(session->user.username);
    char *res_str = cJSON_PrintUnformatted(hist);
    send_ok(session->socket_fd, OP_USER_HISTORY_RES, res_str);
    free(res_str);
    cJSON_Delete(hist);
}

static void handle_user_stats(ClientSession *session) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_USER_STATS_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    cJSON *stats = db_get_user_stats(session->user.username);
    char *res_str = cJSON_PrintUnformatted(stats);
    send_ok(session->socket_fd, OP_USER_STATS_RES, res_str);
    free(res_str);
    cJSON_Delete(stats);
}

static void handle_leaderboard(ClientSession *session, const char *payload) {
    const char *topic = "ALL";
    cJSON *json = cJSON_Parse(payload);
    if (json) {
        cJSON *t = cJSON_GetObjectItem(json, "topic");
        if (t && t->valuestring) topic = t->valuestring;
    }

    cJSON *lb = db_get_leaderboard(topic);
    char *res_str = cJSON_PrintUnformatted(lb);
    send_ok(session->socket_fd, OP_LEADERBOARD_RES, res_str);
    free(res_str);
    cJSON_Delete(lb);
    if (json) cJSON_Delete(json);
}

static void handle_get_logs(ClientSession *session) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_GET_LOGS_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    cJSON *logs = NULL;
    if (is_admin(session)) {
        logs = db_get_activity_logs(200);
    } else if (strcasecmp(session->user.role, "TEACHER") == 0) {
        logs = db_get_teacher_activity_logs(session->user.username, 100);
    } else {
        logs = db_get_user_activity_logs(session->user.username, 50);
    }
    char *res_str = cJSON_PrintUnformatted(logs);
    send_ok(session->socket_fd, OP_GET_LOGS_RES, res_str);
    free(res_str);
    cJSON_Delete(logs);
}

static bool populate_question_from_json(cJSON *json, Question *q, char **out_err) {
    cJSON *content = cJSON_GetObjectItem(json, "content");
    cJSON *opt_a = cJSON_GetObjectItem(json, "optionA");
    cJSON *opt_b = cJSON_GetObjectItem(json, "optionB");
    cJSON *opt_c = cJSON_GetObjectItem(json, "optionC");
    cJSON *opt_d = cJSON_GetObjectItem(json, "optionD");
    cJSON *corr = cJSON_GetObjectItem(json, "correctOption");
    cJSON *exp = cJSON_GetObjectItem(json, "explanation");
    cJSON *cat = cJSON_GetObjectItem(json, "category");
    cJSON *diff = cJSON_GetObjectItem(json, "difficulty");
    cJSON *pub = cJSON_GetObjectItem(json, "isPublic");

    if (!content || !content->valuestring || strlen(content->valuestring) == 0 ||
        !opt_a || !opt_a->valuestring || strlen(opt_a->valuestring) == 0 ||
        !opt_b || !opt_b->valuestring || strlen(opt_b->valuestring) == 0 ||
        !opt_c || !opt_c->valuestring || strlen(opt_c->valuestring) == 0 ||
        !opt_d || !opt_d->valuestring || strlen(opt_d->valuestring) == 0 ||
        !corr || !corr->valuestring) {
        if (out_err) *out_err = "Question content, all 4 options, and correctOption are required.";
        return false;
    }

    const char *c_str = corr->valuestring;
    if (strcasecmp(c_str, "A") != 0 && strcasecmp(c_str, "B") != 0 &&
        strcasecmp(c_str, "C") != 0 && strcasecmp(c_str, "D") != 0) {
        if (out_err) *out_err = "correctOption must be A, B, C, or D.";
        return false;
    }

    const char *d_str = (diff && diff->valuestring && strlen(diff->valuestring) > 0) ? diff->valuestring : "MEDIUM";
    const char *canon_diff = "MEDIUM";
    if (strcasecmp(d_str, "EASY") == 0) canon_diff = "EASY";
    else if (strcasecmp(d_str, "MEDIUM") == 0) canon_diff = "MEDIUM";
    else if (strcasecmp(d_str, "HARD") == 0) canon_diff = "HARD";
    else {
        if (out_err) *out_err = "difficulty must be EASY, MEDIUM, or HARD.";
        return false;
    }

    const char *cat_str = (cat && cat->valuestring && strlen(cat->valuestring) > 0) ? cat->valuestring : "Computer Networking";

    strncpy(q->content, content->valuestring, sizeof(q->content) - 1);
    strncpy(q->option_a, opt_a->valuestring, sizeof(q->option_a) - 1);
    strncpy(q->option_b, opt_b->valuestring, sizeof(q->option_b) - 1);
    strncpy(q->option_c, opt_c->valuestring, sizeof(q->option_c) - 1);
    strncpy(q->option_d, opt_d->valuestring, sizeof(q->option_d) - 1);
    q->correct_option[0] = (c_str[0] >= 'a' && c_str[0] <= 'z') ? (char)(c_str[0] - 32) : c_str[0];
    q->correct_option[1] = '\0';
    strncpy(q->explanation, (exp && exp->valuestring) ? exp->valuestring : "", sizeof(q->explanation) - 1);
    strncpy(q->category, cat_str, sizeof(q->category) - 1);
    strncpy(q->difficulty, canon_diff, sizeof(q->difficulty) - 1);
    q->is_public = (pub && cJSON_IsBool(pub)) ? cJSON_IsTrue(pub) : true;
    return true;
}

static void handle_question_list(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_QUESTION_LIST_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    if (!is_teacher_or_admin(session)) {
        send_error(session->socket_fd, OP_QUESTION_LIST_RES, STATUS_FORBIDDEN, "Only TEACHER or ADMIN can access question bank management!");
        return;
    }

    const char *cat = "ALL";
    const char *diff = "ALL";
    bool mine_only = false;
    const char *author_filter = "";
    cJSON *json = (payload && strlen(payload) > 0) ? cJSON_Parse(payload) : NULL;
    if (json) {
        cJSON *c_item = cJSON_GetObjectItem(json, "category");
        cJSON *d_item = cJSON_GetObjectItem(json, "difficulty");
        cJSON *m_item = cJSON_GetObjectItem(json, "mineOnly");
        cJSON *a_item = cJSON_GetObjectItem(json, "authorFilter");
        if (c_item && c_item->valuestring) cat = c_item->valuestring;
        if (d_item && d_item->valuestring) diff = d_item->valuestring;
        if (m_item && cJSON_IsTrue(m_item)) mine_only = true;
        if (a_item && a_item->valuestring) author_filter = a_item->valuestring;
    }

    cJSON *arr = db_get_questions_for_management(session->user.username, session->user.role,
                                                 cat, diff, mine_only, author_filter);
    cJSON *res = cJSON_CreateObject();
    cJSON_AddBoolToObject(res, "success", true);
    cJSON_AddItemToObject(res, "questions", arr);
    char *res_str = cJSON_PrintUnformatted(res);
    send_ok(session->socket_fd, OP_QUESTION_LIST_RES, res_str);
    free(res_str);
    cJSON_Delete(res);
    if (json) cJSON_Delete(json);
}

static void handle_question_add(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_QUESTION_ADD_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    if (!is_teacher_or_admin(session)) {
        send_error(session->socket_fd, OP_QUESTION_ADD_RES, STATUS_FORBIDDEN, "Only TEACHER or ADMIN can create questions!");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_QUESTION_ADD_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }

    Question q;
    memset(&q, 0, sizeof(Question));
    char *err = NULL;
    if (!populate_question_from_json(json, &q, &err)) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_QUESTION_ADD_RES, STATUS_BAD_REQUEST, err);
        return;
    }
    snprintf(q.created_by, sizeof(q.created_by), "%s", session->user.username);

    int new_id = db_add_question_returning_id(&q);
    cJSON_Delete(json);
    if (new_id > 0) {
        cJSON *res = cJSON_CreateObject();
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddNumberToObject(res, "id", new_id);
        cJSON_AddStringToObject(res, "message", "Question created successfully");
        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_QUESTION_ADD_RES, res_str);
        free(res_str);
        cJSON_Delete(res);

        char details[128];
        snprintf(details, sizeof(details), "Created question #%d (%s, %s)", new_id, q.category, q.is_public ? "PUBLIC" : "EXAM_ONLY");
        db_log_activity(session->user.username, "ADD_QUESTION", details, session->client_ip);
    } else {
        send_error(session->socket_fd, OP_QUESTION_ADD_RES, STATUS_SERVER_ERROR, "Failed to insert question");
    }
}

static void handle_question_update(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    if (!is_teacher_or_admin(session)) {
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_FORBIDDEN, "Only TEACHER or ADMIN can edit questions!");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }
    cJSON *id_item = cJSON_GetObjectItem(json, "id");
    int qid = (id_item && cJSON_IsNumber(id_item)) ? id_item->valueint : 0;
    if (qid <= 0) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_BAD_REQUEST, "Missing valid question id");
        return;
    }

    Question existing;
    if (!db_get_question_by_id(qid, &existing)) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_NOT_FOUND, "Question not found");
        return;
    }
    if (!is_admin(session) && strcasecmp(existing.created_by, session->user.username) != 0) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_FORBIDDEN, "Teachers can only edit their own questions!");
        return;
    }

    Question q;
    memset(&q, 0, sizeof(Question));
    q.id = qid;
    char *err = NULL;
    if (!populate_question_from_json(json, &q, &err)) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_BAD_REQUEST, err);
        return;
    }
    cJSON_Delete(json);

    if (db_update_question(&q)) {
        send_ok(session->socket_fd, OP_QUESTION_UPDATE_RES, "{\"success\":true,\"message\":\"Question updated successfully\"}");
        char details[128];
        snprintf(details, sizeof(details), "Updated question #%d (owner: %s)", qid, existing.created_by);
        db_log_activity(session->user.username, "UPDATE_QUESTION", details, session->client_ip);
    } else {
        send_error(session->socket_fd, OP_QUESTION_UPDATE_RES, STATUS_SERVER_ERROR, "Failed to update question");
    }
}

static void handle_question_delete(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_QUESTION_DELETE_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    if (!is_teacher_or_admin(session)) {
        send_error(session->socket_fd, OP_QUESTION_DELETE_RES, STATUS_FORBIDDEN, "Only TEACHER or ADMIN can delete questions!");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_QUESTION_DELETE_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }
    cJSON *id_item = cJSON_GetObjectItem(json, "id");
    int qid = (id_item && cJSON_IsNumber(id_item)) ? id_item->valueint : 0;
    cJSON_Delete(json);
    if (qid <= 0) {
        send_error(session->socket_fd, OP_QUESTION_DELETE_RES, STATUS_BAD_REQUEST, "Missing valid question id");
        return;
    }

    Question existing;
    if (!db_get_question_by_id(qid, &existing)) {
        send_error(session->socket_fd, OP_QUESTION_DELETE_RES, STATUS_NOT_FOUND, "Question not found");
        return;
    }
    if (!is_admin(session) && strcasecmp(existing.created_by, session->user.username) != 0) {
        send_error(session->socket_fd, OP_QUESTION_DELETE_RES, STATUS_FORBIDDEN, "Teachers can only delete their own questions!");
        return;
    }

    if (db_delete_question(qid)) {
        send_ok(session->socket_fd, OP_QUESTION_DELETE_RES, "{\"success\":true,\"message\":\"Question deleted successfully\"}");
        char details[128];
        snprintf(details, sizeof(details), "Deleted question #%d (owner: %s)", qid, existing.created_by);
        db_log_activity(session->user.username, "DELETE_QUESTION", details, session->client_ip);
    } else {
        send_error(session->socket_fd, OP_QUESTION_DELETE_RES, STATUS_SERVER_ERROR, "Failed to delete question");
    }
}

static void handle_user_list(ClientSession *session) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_USER_LIST_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    if (!is_admin(session)) {
        send_error(session->socket_fd, OP_USER_LIST_RES, STATUS_FORBIDDEN, "Only ADMIN can manage users!");
        return;
    }
    cJSON *users = db_get_all_users_json();
    cJSON *res = cJSON_CreateObject();
    cJSON_AddBoolToObject(res, "success", true);
    cJSON_AddItemToObject(res, "users", users);
    char *res_str = cJSON_PrintUnformatted(res);
    send_ok(session->socket_fd, OP_USER_LIST_RES, res_str);
    free(res_str);
    cJSON_Delete(res);
}

static void handle_user_set_role(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_USER_SET_ROLE_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    if (!is_admin(session)) {
        send_error(session->socket_fd, OP_USER_SET_ROLE_RES, STATUS_FORBIDDEN, "Only ADMIN can change user roles!");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_USER_SET_ROLE_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }
    cJSON *u_item = cJSON_GetObjectItem(json, "username");
    cJSON *r_item = cJSON_GetObjectItem(json, "role");
    if (!u_item || !u_item->valuestring || !r_item || !r_item->valuestring) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_USER_SET_ROLE_RES, STATUS_BAD_REQUEST, "username and role are required");
        return;
    }
    if (strcasecmp(u_item->valuestring, session->user.username) == 0) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_USER_SET_ROLE_RES, STATUS_BAD_REQUEST, "Admin cannot change their own role!");
        return;
    }

    char *err = NULL;
    if (db_set_user_role(u_item->valuestring, r_item->valuestring, &err)) {
        session_update_role_by_username(u_item->valuestring, r_item->valuestring);
        send_ok(session->socket_fd, OP_USER_SET_ROLE_RES, "{\"success\":true,\"message\":\"User role updated successfully\"}");
        char details[128];
        snprintf(details, sizeof(details), "Set role of @%s to %s", u_item->valuestring, r_item->valuestring);
        db_log_activity(session->user.username, "SET_USER_ROLE", details, session->client_ip);
    } else {
        send_error(session->socket_fd, OP_USER_SET_ROLE_RES, STATUS_BAD_REQUEST, err ? err : "Failed to update role");
        if (err) free(err);
    }
    cJSON_Delete(json);
}

static void handle_update_profile(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_UPDATE_PROFILE_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_UPDATE_PROFILE_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }

    cJSON *name_item = cJSON_GetObjectItem(json, "displayName");
    cJSON *email_item = cJSON_GetObjectItem(json, "email");
    cJSON *cur_pw_item = cJSON_GetObjectItem(json, "currentPassword");
    cJSON *new_pw_item = cJSON_GetObjectItem(json, "newPassword");

    const char *d_name = (name_item && name_item->valuestring) ? name_item->valuestring : "";
    const char *email = (email_item && email_item->valuestring) ? email_item->valuestring : "";
    const char *cur_pw = (cur_pw_item && cur_pw_item->valuestring) ? cur_pw_item->valuestring : "";
    const char *new_pw = (new_pw_item && new_pw_item->valuestring) ? new_pw_item->valuestring : "";

    char *err = NULL;
    if (db_update_user_profile(session->user.username, d_name, email, cur_pw, new_pw, &err)) {
        UserProfile updated;
        if (db_get_user_profile(session->user.username, &updated)) {
            session_set_user(session->socket_fd, &updated);
        } else {
            updated = session->user;
        }
        cJSON *res = cJSON_CreateObject();
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddStringToObject(res, "message", "Profile updated successfully");
        cJSON_AddStringToObject(res, "username", updated.username);
        cJSON_AddStringToObject(res, "displayName", updated.display_name);
        cJSON_AddStringToObject(res, "email", updated.email);
        cJSON_AddStringToObject(res, "role", updated.role);

        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_UPDATE_PROFILE_RES, res_str);
        free(res_str);
        cJSON_Delete(res);

        db_log_activity(session->user.username, "UPDATE_PROFILE", "Updated account profile", session->client_ip);
    } else {
        send_error(session->socket_fd, OP_UPDATE_PROFILE_RES, STATUS_BAD_REQUEST, err ? err : "Profile update failed");
        if (err) free(err);
    }
    cJSON_Delete(json);
}

static void handle_completed_room_result(ClientSession *session, const char *payload) {
    if (!session->is_authenticated) {
        send_error(session->socket_fd, OP_COMPLETED_ROOM_RESULT_RES, STATUS_UNAUTHORIZED, "Login required");
        return;
    }
    cJSON *json = cJSON_Parse(payload);
    if (!json) {
        send_error(session->socket_fd, OP_COMPLETED_ROOM_RESULT_RES, STATUS_BAD_REQUEST, "Invalid JSON payload");
        return;
    }
    cJSON *code_item = cJSON_GetObjectItem(json, "roomCode");
    if (!code_item || !code_item->valuestring || strlen(code_item->valuestring) == 0) {
        cJSON_Delete(json);
        send_error(session->socket_fd, OP_COMPLETED_ROOM_RESULT_RES, STATUS_BAD_REQUEST, "Missing roomCode");
        return;
    }

    cJSON *res = room_get_completed_result_json(code_item->valuestring, session->user.username, is_admin(session));
    if (res) {
        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_COMPLETED_ROOM_RESULT_RES, res_str);
        free(res_str);
        cJSON_Delete(res);
    } else {
        send_error(session->socket_fd, OP_COMPLETED_ROOM_RESULT_RES, STATUS_NOT_FOUND, "Completed room results not found");
    }
    cJSON_Delete(json);
}

static void handle_reconnect(ClientSession *session, const char *payload) {
    cJSON *json = cJSON_Parse(payload);
    const char *req_user = NULL;
    const char *req_token = NULL;
    const char *req_room = NULL;

    if (json) {
        cJSON *u = cJSON_GetObjectItem(json, "username");
        cJSON *t = cJSON_GetObjectItem(json, "token");
        cJSON *r = cJSON_GetObjectItem(json, "roomCode");
        if (u && u->valuestring) req_user = u->valuestring;
        if (t && t->valuestring) req_token = t->valuestring;
        if (r && r->valuestring) req_room = r->valuestring;
    }

    if (!session->is_authenticated) {
        if (!req_user || !req_token || !session_verify_token(req_user, req_token)) {
            if (json) cJSON_Delete(json);
            send_error(session->socket_fd, OP_RECONNECT_RES, STATUS_UNAUTHORIZED, "Invalid or expired reconnect token");
            return;
        }
        ClientSession *existing = session_get_by_username(req_user);
        if (existing && existing->socket_fd != session->socket_fd) {
            if (json) cJSON_Delete(json);
            send_error(session->socket_fd, OP_RECONNECT_RES, STATUS_CONFLICT, "Account is already active on another connection");
            return;
        }
        UserProfile profile;
        if (!db_get_user_profile(req_user, &profile)) {
            if (json) cJSON_Delete(json);
            send_error(session->socket_fd, OP_RECONNECT_RES, STATUS_NOT_FOUND, "User not found");
            return;
        }
        session_set_user(session->socket_fd, &profile);
    }

    char resumed_code[16] = "";
    cJSON *res = room_reconnect_participant(req_room, session->user.username, session->socket_fd, resumed_code, sizeof(resumed_code));
    if (res) {
        if (strlen(resumed_code) > 0) {
            session_set_room(session->socket_fd, resumed_code);
            db_log_activity(session->user.username, "RECONNECT", resumed_code, session->client_ip);
            printf("[ROOM] User %s reconnected to room %s\n", session->user.username, resumed_code);
        }
        char *res_str = cJSON_PrintUnformatted(res);
        send_ok(session->socket_fd, OP_RECONNECT_RES, res_str);
        free(res_str);
        cJSON_Delete(res);
    } else {
        send_error(session->socket_fd, OP_RECONNECT_RES, STATUS_SERVER_ERROR, "Reconnect failed");
    }

    if (json) cJSON_Delete(json);
}

void dispatch_packet(ClientSession *session, const PacketHeader *header, const char *payload) {
    uint16_t op = header->opcode;
    printf("[DISPATCH] Received %s from %s\n", opcode_to_string(op), session->client_ip);

    switch (op) {
        case OP_PING:                 handle_ping(session); break;
        case OP_RECONNECT_REQ:        handle_reconnect(session, payload); break;
        case OP_LOGIN_REQ:            handle_login(session, payload); break;
        case OP_REGISTER_REQ:         handle_register(session, payload); break;
        case OP_LOGOUT_REQ:           handle_logout(session); break;
        case OP_UPDATE_PROFILE_REQ:   handle_update_profile(session, payload); break;
        case OP_USER_LIST_REQ:        handle_user_list(session); break;
        case OP_USER_SET_ROLE_REQ:    handle_user_set_role(session, payload); break;
        case OP_SESSION_CHECK_REQ:
            if (session->is_authenticated) {
                send_ok(session->socket_fd, OP_SESSION_CHECK_RES, "{\"authenticated\":true}");
            } else {
                send_error(session->socket_fd, OP_SESSION_CHECK_RES, STATUS_UNAUTHORIZED, "Not authenticated");
            }
            break;

        case OP_PRACTICE_REQ:         handle_practice_request(session, payload); break;
        case OP_PRACTICE_SUBMIT_REQ:  handle_practice_submit(session, payload); break;

        case OP_ROOM_LIST_REQ:        handle_room_list(session); break;
        case OP_COMPLETED_ROOM_RESULT_REQ: handle_completed_room_result(session, payload); break;
        case OP_CREATE_ROOM_REQ:      handle_create_room(session, payload); break;
        case OP_JOIN_ROOM_REQ:        handle_join_room(session, payload); break;
        case OP_TOGGLE_READY_REQ:     handle_toggle_ready(session); break;
        case OP_START_ROOM_REQ:       handle_start_room(session); break;
        case OP_LEAVE_ROOM_REQ:       handle_leave_room(session); break;
        case OP_HOST_END_EXAM_REQ:    handle_host_end_exam(session, payload); break;
        case OP_SUBMIT_ANSWER_REQ:    handle_submit_answer(session, payload); break;
        case OP_SUBMIT_EXAM_REQ:      handle_submit_exam(session, payload); break;
        case OP_CHEAT_ALERT:          handle_cheat_alert(session, payload); break;
        case OP_ROOM_CHAT_REQ:        handle_room_chat(session, payload); break;

        case OP_USER_HISTORY_REQ:     handle_user_history(session); break;
        case OP_USER_STATS_REQ:       handle_user_stats(session); break;
        case OP_LEADERBOARD_REQ:      handle_leaderboard(session, payload); break;
        case OP_GET_LOGS_REQ:         handle_get_logs(session); break;
        case OP_QUESTION_LIST_REQ:    handle_question_list(session, payload); break;
        case OP_QUESTION_ADD_REQ:     handle_question_add(session, payload); break;
        case OP_QUESTION_UPDATE_REQ:  handle_question_update(session, payload); break;
        case OP_QUESTION_DELETE_REQ:  handle_question_delete(session, payload); break;

        default:
            fprintf(stderr, "[WARN] Unhandled OpCode: 0x%04X\n", op);
            send_error(session->socket_fd, op, STATUS_BAD_REQUEST, "Unknown or unhandled OpCode");
            break;
    }
}
