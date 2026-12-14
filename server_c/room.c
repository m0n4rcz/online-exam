#include "room.h"
#include "codec.h"
#include "session.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <pthread.h>

#ifdef _WIN32
    #include <windows.h>
    #define sleep_ms(ms) Sleep(ms)
#else
    #include <unistd.h>
    #define sleep_ms(ms) usleep((ms) * 1000)
#endif

static ExamRoom rooms[MAX_ROOMS];
static int room_count = 0;
static pthread_mutex_t room_mutex = PTHREAD_MUTEX_INITIALIZER;

static cJSON* grade_participant_locked(ExamRoom *r, int p_idx, bool is_early, bool notify_others);

static void generate_room_code(char *out_code) {
    const char chars[] = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    for (int i = 0; i < 6; i++) {
        out_code[i] = chars[rand() % (sizeof(chars) - 1)];
    }
    out_code[6] = '\0';
}

void room_manager_init(void) {
    pthread_mutex_lock(&room_mutex);
    memset(rooms, 0, sizeof(rooms));
    room_count = 0;
    pthread_mutex_unlock(&room_mutex);
}

ExamRoom* room_get(const char *room_code) {
    if (!room_code) return NULL;
    for (int i = 0; i < room_count; i++) {
        if (strcasecmp(rooms[i].room_code, room_code) == 0) {
            return &rooms[i];
        }
    }
    return NULL;
}

static cJSON* room_to_json(const ExamRoom *r) {
    cJSON *obj = cJSON_CreateObject();
    cJSON_AddStringToObject(obj, "roomCode", r->room_code);
    cJSON_AddStringToObject(obj, "roomName", r->room_name);
    cJSON_AddStringToObject(obj, "hostUsername", r->host_username);
    cJSON_AddStringToObject(obj, "hostDisplayName", r->host_display_name);
    cJSON_AddStringToObject(obj, "status", r->status);
    cJSON_AddNumberToObject(obj, "currentParticipants", r->participant_count);
    cJSON_AddNumberToObject(obj, "maxParticipants", r->max_participants);
    cJSON_AddNumberToObject(obj, "questionCount", r->question_count);
    cJSON_AddNumberToObject(obj, "durationMinutes", r->duration_minutes);
    cJSON_AddStringToObject(obj, "topic", r->topic);
    cJSON_AddStringToObject(obj, "difficulty", r->difficulty);
    cJSON_AddStringToObject(obj, "questionScope", strlen(r->question_scope) > 0 ? r->question_scope : "ALL");
    cJSON_AddBoolToObject(obj, "hasPassword", strlen(r->room_password) > 0);
    cJSON_AddNumberToObject(obj, "createdAt", (double)r->created_at);
    return obj;
}

cJSON* room_get_list_json(void) {
    pthread_mutex_lock(&room_mutex);
    cJSON *root = cJSON_CreateObject();
    cJSON *arr = cJSON_CreateArray();
    for (int i = 0; i < room_count; i++) {
        cJSON_AddItemToArray(arr, room_to_json(&rooms[i]));
    }
    cJSON_AddItemToObject(root, "rooms", arr);
    pthread_mutex_unlock(&room_mutex);
    return root;
}

cJSON* room_get_completed_result_json(const char *room_code, const char *requester_username, bool is_admin) {
    if (!room_code || strlen(room_code) == 0) return NULL;
    char room_name[128] = "Phòng thi";
    char topic[64] = "ALL";
    char difficulty[32] = "ALL";
    char status[32] = "FINISHED";
    int q_count = 0;
    int dur_min = 0;
    long long created_at = 0;
    bool found_in_mem = false;

    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (r) {
        if (strcmp(r->status, "FINISHED") != 0 &&
            !is_admin &&
            (!requester_username || strcasecmp(r->host_username, requester_username) != 0)) {
            pthread_mutex_unlock(&room_mutex);
            return NULL;
        }
        found_in_mem = true;
        strncpy(room_name, r->room_name, sizeof(room_name) - 1);
        strncpy(topic, r->topic, sizeof(topic) - 1);
        strncpy(difficulty, r->difficulty, sizeof(difficulty) - 1);
        strncpy(status, r->status, sizeof(status) - 1);
        q_count = r->full_question_count > 0 ? r->full_question_count : r->question_count;
        dur_min = r->duration_minutes;
        created_at = r->created_at;
    }
    pthread_mutex_unlock(&room_mutex);

    cJSON *results = db_get_room_results(room_code, created_at);
    if (!found_in_mem && cJSON_GetArraySize(results) == 0) {
        cJSON_Delete(results);
        return NULL;
    }

    cJSON *res = cJSON_CreateObject();
    cJSON_AddBoolToObject(res, "success", true);
    cJSON_AddStringToObject(res, "roomCode", room_code);
    cJSON_AddStringToObject(res, "roomName", room_name);
    cJSON_AddStringToObject(res, "topic", topic);
    cJSON_AddStringToObject(res, "difficulty", difficulty);
    cJSON_AddStringToObject(res, "status", status);
    cJSON_AddNumberToObject(res, "questionCount", q_count);
    cJSON_AddNumberToObject(res, "durationMinutes", dur_min);
    cJSON_AddItemToObject(res, "results", results);
    return res;
}

cJSON* room_get_participants_json(const char *room_code) {
    pthread_mutex_lock(&room_mutex);
    cJSON *part_arr = cJSON_CreateArray();
    ExamRoom *r = room_get(room_code);
    if (r) {
        for (int i = 0; i < r->participant_count; i++) {
            cJSON *p = cJSON_CreateObject();
            cJSON_AddStringToObject(p, "username", r->participants[i].username);
            cJSON_AddStringToObject(p, "displayName", r->participants[i].display_name);
            cJSON_AddBoolToObject(p, "host", r->participants[i].is_host);
            cJSON_AddBoolToObject(p, "ready", r->participants[i].is_ready);
            cJSON_AddBoolToObject(p, "submitted", r->participants[i].is_submitted);
            cJSON_AddBoolToObject(p, "connected", r->participants[i].is_connected);
            cJSON_AddItemToArray(part_arr, p);
        }
    }
    pthread_mutex_unlock(&room_mutex);
    return part_arr;
}

static void broadcast_room_update(ExamRoom *r) {
    cJSON *root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "roomCode", r->room_code);
    cJSON_AddStringToObject(root, "roomStatus", r->status);
    cJSON *part_arr = cJSON_CreateArray();
    for (int i = 0; i < r->participant_count; i++) {
        cJSON *p = cJSON_CreateObject();
        cJSON_AddStringToObject(p, "username", r->participants[i].username);
        cJSON_AddStringToObject(p, "displayName", r->participants[i].display_name);
        cJSON_AddBoolToObject(p, "host", r->participants[i].is_host);
        cJSON_AddBoolToObject(p, "ready", r->participants[i].is_ready);
        cJSON_AddBoolToObject(p, "submitted", r->participants[i].is_submitted);
        cJSON_AddBoolToObject(p, "connected", r->participants[i].is_connected);
        cJSON_AddItemToArray(part_arr, p);
    }
    cJSON_AddItemToObject(root, "participants", part_arr);
    char *json = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);

    for (int i = 0; i < r->participant_count; i++) {
        if (r->participants[i].socket_fd > 0) {
            send_packet(r->participants[i].socket_fd, OP_EVENT_ROOM_UPDATE, STATUS_OK, json);
        }
    }
    free(json);
}

void room_broadcast(const char *room_code, uint16_t opcode, uint16_t status, const char *json) {
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (r) {
        for (int i = 0; i < r->participant_count; i++) {
            if (r->participants[i].socket_fd > 0) {
                send_packet(r->participants[i].socket_fd, opcode, status, json);
            }
        }
    }
    pthread_mutex_unlock(&room_mutex);
}

void room_broadcast_except(const char *room_code, int except_fd, uint16_t opcode, uint16_t status, const char *json) {
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (r) {
        for (int i = 0; i < r->participant_count; i++) {
            if (r->participants[i].socket_fd > 0 && r->participants[i].socket_fd != except_fd) {
                send_packet(r->participants[i].socket_fd, opcode, status, json);
            }
        }
    }
    pthread_mutex_unlock(&room_mutex);
}

ExamRoom* room_create(const char *name, int duration_min, int q_count,
                      const char *topic, const char *difficulty, const char *question_scope,
                      int max_p, const char *password,
                      const char *host_user, const char *host_name, const char *host_role, int host_socket) {
    pthread_mutex_lock(&room_mutex);
    if (room_count >= MAX_ROOMS) {
        // Evict the oldest empty FINISHED room if pool is full
        int evict_idx = -1;
        for (int i = 0; i < room_count; i++) {
            if (strcmp(rooms[i].status, "FINISHED") == 0 && rooms[i].participant_count == 0) {
                evict_idx = i;
                break;
            }
        }
        if (evict_idx >= 0) {
            for (int j = evict_idx; j < room_count - 1; j++) {
                rooms[j] = rooms[j + 1];
            }
            memset(&rooms[room_count - 1], 0, sizeof(ExamRoom));
            room_count--;
        } else {
            pthread_mutex_unlock(&room_mutex);
            return NULL;
        }
    }

    char unique_code[16];
    int attempts = 0;
    do {
        generate_room_code(unique_code);
        attempts++;
    } while (room_get(unique_code) != NULL && attempts < 100);

    ExamRoom *r = &rooms[room_count++];
    memset(r, 0, sizeof(ExamRoom));
    strncpy(r->room_code, unique_code, sizeof(r->room_code) - 1);
    strncpy(r->room_name, (name && strlen(name) > 0) ? name : "Exam Room", sizeof(r->room_name) - 1);
    strncpy(r->host_username, host_user, sizeof(r->host_username) - 1);
    strncpy(r->host_display_name, (host_name && strlen(host_name) > 0) ? host_name : host_user, sizeof(r->host_display_name) - 1);
    strncpy(r->host_role, (host_role && strlen(host_role) > 0) ? host_role : "TEACHER", sizeof(r->host_role) - 1);
    strncpy(r->topic, (topic && strlen(topic) > 0) ? topic : "ALL", sizeof(r->topic) - 1);
    strncpy(r->difficulty, (difficulty && strlen(difficulty) > 0) ? difficulty : "ALL", sizeof(r->difficulty) - 1);
    if (question_scope && strcasecmp(question_scope, "MINE") == 0) {
        strcpy(r->question_scope, "MINE");
    } else {
        strcpy(r->question_scope, "ALL");
    }
    r->duration_minutes = duration_min > 0 ? duration_min : 10;
    r->question_count = q_count > 0 ? (q_count > MAX_ROOM_QUESTIONS ? MAX_ROOM_QUESTIONS : q_count) : 5;
    r->max_participants = max_p > 0 ? (max_p > MAX_PARTICIPANTS_PER_ROOM ? MAX_PARTICIPANTS_PER_ROOM : max_p) : 30;
    if (password) strncpy(r->room_password, password, sizeof(r->room_password) - 1);
    strcpy(r->status, "NOT_STARTED");
    r->created_at = (long long)time(NULL) * 1000;

    // Add host as participant
    r->participant_count = 1;
    strncpy(r->participants[0].username, host_user, sizeof(r->participants[0].username) - 1);
    strncpy(r->participants[0].display_name, r->host_display_name, sizeof(r->participants[0].display_name) - 1);
    strncpy(r->participants[0].role, r->host_role, sizeof(r->participants[0].role) - 1);
    r->participants[0].is_host = true;
    r->participants[0].is_ready = true;
    r->participants[0].is_connected = true;
    r->participants[0].socket_fd = host_socket;

    pthread_mutex_unlock(&room_mutex);
    return r;
}

bool room_add_participant(const char *room_code, const char *username, const char *display_name, const char *role, int socket_fd, const char *password, char **out_error) {
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Room not found!");
        return false;
    }

    if (strcmp(r->status, "NOT_STARTED") != 0) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Exam has already started or finished!");
        return false;
    }

    if (r->max_participants > 0 && r->participant_count >= r->max_participants) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Room is full!");
        return false;
    }

    if (strlen(r->room_password) > 0) {
        if (!password || strcmp(r->room_password, password) != 0) {
            pthread_mutex_unlock(&room_mutex);
            if (out_error) *out_error = strdup("Incorrect room password!");
            return false;
        }
    }

    // Check if already in room
    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->participants[i].username, username) == 0) {
            r->participants[i].socket_fd = socket_fd;
            r->participants[i].is_connected = true;
            if (role && strlen(role) > 0) {
                memset(r->participants[i].role, 0, sizeof(r->participants[i].role));
                strncpy(r->participants[i].role, role, sizeof(r->participants[i].role) - 1);
            }
            broadcast_room_update(r);
            pthread_mutex_unlock(&room_mutex);
            return true;
        }
    }

    // Add new participant
    Participant *p = &r->participants[r->participant_count++];
    strncpy(p->username, username, sizeof(p->username) - 1);
    strncpy(p->display_name, (display_name && strlen(display_name) > 0) ? display_name : username, sizeof(p->display_name) - 1);
    strncpy(p->role, (role && strlen(role) > 0) ? role : "STUDENT", sizeof(p->role) - 1);
    p->is_host = false;
    p->is_ready = false;
    p->is_submitted = false;
    p->is_connected = true;
    p->socket_fd = socket_fd;
    p->cheat_warnings = 0;
    p->last_cheat_at = 0;

    broadcast_room_update(r);
    pthread_mutex_unlock(&room_mutex);
    return true;
}

static void remove_participant_locked(ExamRoom *r, int idx) {
    if (!r || idx < 0 || idx >= r->participant_count) return;
    bool was_host = r->participants[idx].is_host;
    for (int i = idx; i < r->participant_count - 1; i++) {
        r->participants[i] = r->participants[i + 1];
        r->user_answers[i] = r->user_answers[i + 1];
    }
    memset(&r->participants[r->participant_count - 1], 0, sizeof(Participant));
    memset(&r->user_answers[r->participant_count - 1], 0, sizeof(ParticipantAnswers));
    r->participant_count--;

    if (r->participant_count == 0) {
        r->is_timer_running = false;
        if (strcmp(r->status, "FINISHED") != 0) {
            int r_idx = (int)(r - rooms);
            for (int j = r_idx; j < room_count - 1; j++) {
                rooms[j] = rooms[j + 1];
            }
            memset(&rooms[room_count - 1], 0, sizeof(ExamRoom));
            room_count--;
        }
    } else {
        if (was_host) {
            // Only promote another TEACHER or ADMIN; never elevate a STUDENT to host
            int next_host = -1;
            for (int i = 0; i < r->participant_count; i++) {
                if (strcasecmp(r->participants[i].role, "TEACHER") == 0 ||
                    strcasecmp(r->participants[i].role, "ADMIN") == 0) {
                    next_host = i;
                    break;
                }
            }
            if (next_host >= 0) {
                r->participants[next_host].is_host = true;
                r->participants[next_host].is_ready = true;
                memset(r->host_username, 0, sizeof(r->host_username));
                memset(r->host_display_name, 0, sizeof(r->host_display_name));
                memset(r->host_role, 0, sizeof(r->host_role));
                strncpy(r->host_username, r->participants[next_host].username, sizeof(r->host_username) - 1);
                strncpy(r->host_display_name, r->participants[next_host].display_name, sizeof(r->host_display_name) - 1);
                strncpy(r->host_role, r->participants[next_host].role, sizeof(r->host_role) - 1);
                broadcast_room_update(r);
            } else if (strcmp(r->status, "NOT_STARTED") == 0) {
                // Cancel room so students are cleanly returned to lobby
                cJSON *cancel_obj = cJSON_CreateObject();
                cJSON_AddStringToObject(cancel_obj, "roomCode", r->room_code);
                cJSON_AddStringToObject(cancel_obj, "roomStatus", "CANCELLED");
                cJSON_AddStringToObject(cancel_obj, "message", "Host left the room. Room cancelled.");
                cJSON_AddItemToObject(cancel_obj, "participants", cJSON_CreateArray());
                char *cancel_json = cJSON_PrintUnformatted(cancel_obj);
                cJSON_Delete(cancel_obj);

                for (int i = 0; i < r->participant_count; i++) {
                    int fd = r->participants[i].socket_fd;
                    if (fd > 0) {
                        session_set_room(fd, NULL);
                        send_packet(fd, OP_EVENT_ROOM_UPDATE, STATUS_OK, cancel_json);
                    }
                }
                free(cancel_json);

                r->is_timer_running = false;
                int r_idx = (int)(r - rooms);
                for (int j = r_idx; j < room_count - 1; j++) {
                    rooms[j] = rooms[j + 1];
                }
                memset(&rooms[room_count - 1], 0, sizeof(ExamRoom));
                room_count--;
                return;
            }
        }
        broadcast_room_update(r);
    }
}

bool room_remove_participant(const char *room_code, const char *username) {
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r) {
        pthread_mutex_unlock(&room_mutex);
        return false;
    }

    int idx = -1;
    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->participants[i].username, username) == 0) {
            idx = i;
            break;
        }
    }

    if (idx >= 0) {
        remove_participant_locked(r, idx);
    }
    pthread_mutex_unlock(&room_mutex);
    return true;
}

void room_handle_disconnect(const char *room_code, const char *username) {
    if (!room_code || !username) return;
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r) {
        pthread_mutex_unlock(&room_mutex);
        return;
    }

    int idx = -1;
    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->participants[i].username, username) == 0) {
            idx = i;
            break;
        }
    }
    if (idx < 0) {
        pthread_mutex_unlock(&room_mutex);
        return;
    }

    if (strcmp(r->status, "NOT_STARTED") == 0) {
        remove_participant_locked(r, idx);
    } else {
        // Keep participant slot and in-flight answers during IN_PROGRESS / FINISHED
        r->participants[idx].is_connected = false;
        r->participants[idx].socket_fd = -1;
        printf("[ROOM] Preserving seat for disconnected user %s in room %s (%s)\n",
               username, r->room_code, r->status);
        broadcast_room_update(r);
    }
    pthread_mutex_unlock(&room_mutex);
}

bool room_find_active_for_user(const char *username, char *out_room_code, size_t max_len) {
    if (!username || !out_room_code || max_len == 0) return false;
    out_room_code[0] = '\0';
    pthread_mutex_lock(&room_mutex);
    for (int i = 0; i < room_count; i++) {
        if (strcmp(rooms[i].status, "IN_PROGRESS") == 0) {
            for (int j = 0; j < rooms[i].participant_count; j++) {
                if (strcasecmp(rooms[i].participants[j].username, username) == 0 &&
                    !rooms[i].participants[j].is_submitted) {
                    strncpy(out_room_code, rooms[i].room_code, max_len - 1);
                    out_room_code[max_len - 1] = '\0';
                    pthread_mutex_unlock(&room_mutex);
                    return true;
                }
            }
        }
    }
    pthread_mutex_unlock(&room_mutex);
    return false;
}

cJSON* room_reconnect_participant(const char *room_code, const char *username, int new_socket_fd, char *out_room_code, size_t max_len) {
    if (!username) return NULL;
    if (out_room_code && max_len > 0) out_room_code[0] = '\0';

    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = NULL;
    int p_idx = -1;

    if (room_code && strlen(room_code) > 0) {
        r = room_get(room_code);
        if (r) {
            for (int j = 0; j < r->participant_count; j++) {
                if (strcasecmp(r->participants[j].username, username) == 0) {
                    p_idx = j;
                    break;
                }
            }
        }
    } else {
        for (int i = 0; i < room_count && !r; i++) {
            if (strcmp(rooms[i].status, "IN_PROGRESS") == 0) {
                for (int j = 0; j < rooms[i].participant_count; j++) {
                    if (strcasecmp(rooms[i].participants[j].username, username) == 0 &&
                        !rooms[i].participants[j].is_submitted) {
                        r = &rooms[i];
                        p_idx = j;
                        break;
                    }
                }
            }
        }
    }

    cJSON *res = cJSON_CreateObject();
    if (!r || p_idx < 0) {
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddBoolToObject(res, "reconnectedToRoom", false);
        cJSON_AddStringToObject(res, "message", "No active exam session found");
        pthread_mutex_unlock(&room_mutex);
        return res;
    }

    if (strcmp(r->status, "IN_PROGRESS") != 0 || r->participants[p_idx].is_submitted) {
        cJSON_AddBoolToObject(res, "success", true);
        cJSON_AddBoolToObject(res, "reconnectedToRoom", false);
        cJSON_AddBoolToObject(res, "alreadySubmitted", r->participants[p_idx].is_submitted);
        cJSON_AddStringToObject(res, "roomStatus", r->status);
        cJSON_AddStringToObject(res, "message", "Exam has already ended or been submitted");
        pthread_mutex_unlock(&room_mutex);
        return res;
    }

    // Restore live socket & online state
    r->participants[p_idx].socket_fd = new_socket_fd;
    r->participants[p_idx].is_connected = true;
    if (out_room_code && max_len > 0) {
        strncpy(out_room_code, r->room_code, max_len - 1);
        out_room_code[max_len - 1] = '\0';
    }

    cJSON_AddBoolToObject(res, "success", true);
    cJSON_AddBoolToObject(res, "reconnectedToRoom", true);
    cJSON_AddStringToObject(res, "roomCode", r->room_code);
    cJSON_AddStringToObject(res, "roomName", r->room_name);
    cJSON_AddStringToObject(res, "hostUsername", r->host_username);
    cJSON_AddNumberToObject(res, "durationMinutes", r->duration_minutes);
    cJSON_AddNumberToObject(res, "durationSeconds", r->duration_minutes * 60);
    cJSON_AddNumberToObject(res, "secondsRemaining", r->seconds_remaining);
    cJSON_AddNumberToObject(res, "cheatWarnings", r->participants[p_idx].cheat_warnings);

    cJSON *q_arr = cJSON_CreateArray();
    for (int i = 0; i < r->full_question_count; i++) {
        cJSON *q = cJSON_CreateObject();
        cJSON_AddNumberToObject(q, "id", r->full_questions[i].id);
        cJSON_AddNumberToObject(q, "questionNumber", i + 1);
        cJSON_AddStringToObject(q, "content", r->full_questions[i].content);
        cJSON_AddStringToObject(q, "optionA", r->full_questions[i].option_a);
        cJSON_AddStringToObject(q, "optionB", r->full_questions[i].option_b);
        cJSON_AddStringToObject(q, "optionC", r->full_questions[i].option_c);
        cJSON_AddStringToObject(q, "optionD", r->full_questions[i].option_d);
        cJSON_AddStringToObject(q, "category", r->full_questions[i].category);
        cJSON_AddStringToObject(q, "difficulty", r->full_questions[i].difficulty);
        cJSON_AddItemToArray(q_arr, q);
    }
    cJSON_AddItemToObject(res, "questions", q_arr);

    // Restore previously recorded answers
    cJSON *saved = cJSON_CreateObject();
    ParticipantAnswers *pa = NULL;
    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->user_answers[i].username, username) == 0) {
            pa = &r->user_answers[i];
            break;
        }
    }
    if (pa) {
        for (int k = 0; k < pa->answer_count; k++) {
            char key[32];
            snprintf(key, sizeof(key), "%d", pa->answers[k].question_id);
            cJSON_AddStringToObject(saved, key, pa->answers[k].selected_option);
        }
    }
    cJSON_AddItemToObject(res, "savedAnswers", saved);

    broadcast_room_update(r);
    pthread_mutex_unlock(&room_mutex);
    return res;
}

bool room_toggle_ready(const char *room_code, const char *username) {
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r) {
        pthread_mutex_unlock(&room_mutex);
        return false;
    }

    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->participants[i].username, username) == 0) {
            if (!r->participants[i].is_host) {
                r->participants[i].is_ready = !r->participants[i].is_ready;
                broadcast_room_update(r);
            }
            break;
        }
    }
    pthread_mutex_unlock(&room_mutex);
    return true;
}

static void* room_timer_worker(void *arg) {
    char room_code[16];
    strncpy(room_code, (const char*)arg, sizeof(room_code) - 1);
    free(arg);

    while (1) {
        sleep_ms(1000);
        pthread_mutex_lock(&room_mutex);
        ExamRoom *r = room_get(room_code);
        if (!r || !r->is_timer_running) {
            pthread_mutex_unlock(&room_mutex);
            break;
        }

        r->seconds_remaining--;
        int sec = r->seconds_remaining;

        // Broadcast tick
        char tick_json[128];
        snprintf(tick_json, sizeof(tick_json), "{\"roomCode\":\"%s\",\"secondsRemaining\":%d}", room_code, sec);
        for (int i = 0; i < r->participant_count; i++) {
            if (r->participants[i].socket_fd > 0 && !r->participants[i].is_submitted) {
                send_packet(r->participants[i].socket_fd, OP_EVENT_EXAM_TICK, STATUS_OK, tick_json);
            }
        }

        if (sec <= 0) {
            strcpy(r->status, "FINISHED");
            r->is_timer_running = false;
            // Broadcast exam ended to connected participants, and auto-grade disconnected ones
            for (int i = 0; i < r->participant_count; i++) {
                if (r->participants[i].socket_fd > 0 && r->participants[i].is_connected) {
                    if (!r->participants[i].is_submitted) {
                        send_packet(r->participants[i].socket_fd, OP_EVENT_EXAM_ENDED, STATUS_OK, "{\"message\":\"Time expired!\"}");
                    }
                } else if (!r->participants[i].is_submitted) {
                    cJSON *auto_res = grade_participant_locked(r, i, false, false);
                    if (auto_res) {
                        printf("[EXAM] Auto-graded disconnected user %s on time expiry in room %s\n",
                               r->participants[i].username, r->room_code);
                        cJSON_Delete(auto_res);
                    }
                }
            }
            pthread_mutex_unlock(&room_mutex);
            break;
        }
        pthread_mutex_unlock(&room_mutex);
    }
    return NULL;
}

bool room_start_exam(const char *room_code, const char *host_username, char **out_error) {
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Room not found!");
        return false;
    }

    if (strcasecmp(r->host_username, host_username) != 0) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Only host can start the exam!");
        return false;
    }

    if (strcmp(r->status, "NOT_STARTED") != 0) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Exam has already started or finished!");
        return false;
    }

    for (int i = 0; i < r->participant_count; i++) {
        if (!r->participants[i].is_host && !r->participants[i].is_ready) {
            pthread_mutex_unlock(&room_mutex);
            if (out_error) *out_error = strdup("All participants must be ready before starting!");
            return false;
        }
    }

    // Sample questions from database honoring room questionScope and host role
    Question *qs = NULL;
    const char *author_only = (strcasecmp(r->question_scope, "MINE") == 0) ? r->host_username : NULL;
    const char *viewer_owner = (strcasecmp(r->host_role, "ADMIN") == 0) ? NULL : r->host_username;
    int fetched = db_get_questions_filtered(r->topic, r->difficulty, r->question_count,
                                            author_only, viewer_owner, false, &qs);
    if (fetched <= 0 || !qs) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Not enough questions in database matching criteria!");
        return false;
    }

    if (fetched > MAX_ROOM_QUESTIONS) {
        fetched = MAX_ROOM_QUESTIONS;
    }
    r->full_question_count = fetched;
    for (int i = 0; i < fetched; i++) {
        r->full_questions[i] = qs[i];
    }
    free(qs);

    strcpy(r->status, "IN_PROGRESS");
    r->seconds_remaining = r->duration_minutes * 60;
    r->is_timer_running = true;

    // 1. Broadcast EVENT_ROOM_START
    for (int i = 0; i < r->participant_count; i++) {
        if (r->participants[i].socket_fd > 0) {
            send_packet(r->participants[i].socket_fd, OP_EVENT_ROOM_START, STATUS_OK, "{\"message\":\"Exam starting!\"}");
        }
    }

    // 2. Broadcast sanitized EXAM_INIT_DATA
    cJSON *init_obj = cJSON_CreateObject();
    cJSON_AddStringToObject(init_obj, "roomCode", r->room_code);
    cJSON_AddStringToObject(init_obj, "hostUsername", r->host_username);
    cJSON_AddNumberToObject(init_obj, "durationMinutes", r->duration_minutes);
    cJSON_AddNumberToObject(init_obj, "durationSeconds", r->seconds_remaining);
    cJSON *q_arr = cJSON_CreateArray();
    for (int i = 0; i < r->full_question_count; i++) {
        cJSON *q = cJSON_CreateObject();
        cJSON_AddNumberToObject(q, "id", r->full_questions[i].id);
        cJSON_AddNumberToObject(q, "questionNumber", i + 1);
        cJSON_AddStringToObject(q, "content", r->full_questions[i].content);
        cJSON_AddStringToObject(q, "optionA", r->full_questions[i].option_a);
        cJSON_AddStringToObject(q, "optionB", r->full_questions[i].option_b);
        cJSON_AddStringToObject(q, "optionC", r->full_questions[i].option_c);
        cJSON_AddStringToObject(q, "optionD", r->full_questions[i].option_d);
        cJSON_AddStringToObject(q, "category", r->full_questions[i].category);
        cJSON_AddStringToObject(q, "difficulty", r->full_questions[i].difficulty);
        cJSON_AddItemToArray(q_arr, q);
    }
    cJSON_AddItemToObject(init_obj, "questions", q_arr);
    char *init_json = cJSON_PrintUnformatted(init_obj);
    cJSON_Delete(init_obj);

    for (int i = 0; i < r->participant_count; i++) {
        if (r->participants[i].socket_fd > 0) {
            send_packet(r->participants[i].socket_fd, OP_EXAM_INIT_DATA, STATUS_OK, init_json);
        }
    }
    free(init_json);

    // Launch background timer thread
    char *code_arg = strdup(room_code);
    pthread_create(&r->timer_thread, NULL, room_timer_worker, code_arg);
    pthread_detach(r->timer_thread);

    pthread_mutex_unlock(&room_mutex);
    return true;
}

bool room_is_not_started(const char *room_code) {
    if (!room_code || strlen(room_code) == 0) return false;
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    bool ok = (r && strcmp(r->status, "NOT_STARTED") == 0);
    pthread_mutex_unlock(&room_mutex);
    return ok;
}

void room_record_answer(const char *room_code, const char *username, int question_id, const char *answer) {
    if (!room_code || !username || !answer) return;
    if (strcasecmp(answer, "A") != 0 && strcasecmp(answer, "B") != 0 &&
        strcasecmp(answer, "C") != 0 && strcasecmp(answer, "D") != 0) {
        return;
    }
    char norm_ans[8] = {0};
    norm_ans[0] = (answer[0] >= 'a' && answer[0] <= 'z') ? (char)(answer[0] - 32) : answer[0];

    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (r) {
        if (strcmp(r->status, "IN_PROGRESS") != 0) {
            pthread_mutex_unlock(&room_mutex);
            return;
        }
        bool valid_qid = false;
        for (int q = 0; q < r->full_question_count; q++) {
            if (r->full_questions[q].id == question_id) {
                valid_qid = true;
                break;
            }
        }
        if (!valid_qid) {
            pthread_mutex_unlock(&room_mutex);
            return;
        }
        int p_idx = -1;
        for (int i = 0; i < r->participant_count; i++) {
            if (strcasecmp(r->participants[i].username, username) == 0) {
                if (r->participants[i].is_submitted) {
                    pthread_mutex_unlock(&room_mutex);
                    return;
                }
                p_idx = i;
                break;
            }
        }
        if (p_idx >= 0) {
            ParticipantAnswers *pa = &r->user_answers[p_idx];
            strncpy(pa->username, username, sizeof(pa->username) - 1);
            bool updated = false;
            for (int k = 0; k < pa->answer_count; k++) {
                if (pa->answers[k].question_id == question_id) {
                    strncpy(pa->answers[k].selected_option, norm_ans, sizeof(pa->answers[k].selected_option) - 1);
                    updated = true;
                    break;
                }
            }
            if (!updated && pa->answer_count < MAX_ROOM_QUESTIONS) {
                pa->answers[pa->answer_count].question_id = question_id;
                strncpy(pa->answers[pa->answer_count].selected_option, norm_ans, sizeof(pa->answers[pa->answer_count].selected_option) - 1);
                pa->answer_count++;
            }
        }
    }
    pthread_mutex_unlock(&room_mutex);
}

static cJSON* grade_participant_locked(ExamRoom *r, int p_idx, bool is_early, bool notify_others) {
    if (!r || p_idx < 0 || p_idx >= r->participant_count) return NULL;
    const char *username = r->participants[p_idx].username;
    r->participants[p_idx].is_submitted = true;

    // Authoritative server-side elapsed time calculation
    int total_duration_sec = r->duration_minutes * 60;
    int actual_time_spent = total_duration_sec - r->seconds_remaining;
    if (actual_time_spent < 0) actual_time_spent = 0;
    if (actual_time_spent > total_duration_sec) actual_time_spent = total_duration_sec;

    // Find saved answers
    ParticipantAnswers *pa = NULL;
    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->user_answers[i].username, username) == 0) {
            pa = &r->user_answers[i];
            break;
        }
    }

    int correct_count = 0;
    cJSON *review_arr = cJSON_CreateArray();

    for (int i = 0; i < r->full_question_count; i++) {
        Question *fq = &r->full_questions[i];
        char student_choice[8] = "";
        if (pa) {
            for (int k = 0; k < pa->answer_count; k++) {
                if (pa->answers[k].question_id == fq->id) {
                    strncpy(student_choice, pa->answers[k].selected_option, sizeof(student_choice) - 1);
                    break;
                }
            }
        }

        bool is_correct = (strcasecmp(student_choice, fq->correct_option) == 0);
        if (is_correct) correct_count++;

        cJSON *rev = cJSON_CreateObject();
        cJSON_AddNumberToObject(rev, "questionId", fq->id);
        cJSON_AddNumberToObject(rev, "questionNumber", i + 1);
        cJSON_AddStringToObject(rev, "prompt", fq->content);
        cJSON_AddStringToObject(rev, "studentChoice", student_choice);
        cJSON_AddStringToObject(rev, "correctChoice", fq->correct_option);
        cJSON_AddBoolToObject(rev, "correct", is_correct);
        cJSON_AddStringToObject(rev, "explanation", fq->explanation);
        cJSON_AddItemToArray(review_arr, rev);
    }

    int total_q = r->full_question_count;
    double score = (total_q > 0) ? ((double)correct_count / total_q) * 10.0 : 0.0;

    // Save exam record
    int cheats = r->participants[p_idx].cheat_warnings;
    db_save_exam_record_ex(username, "MULTIPLAYER", r->room_name, r->room_code, r->topic, r->difficulty,
                           score, correct_count, total_q, actual_time_spent, cheats);

    // Build ExamResultDTO JSON
    cJSON *res = cJSON_CreateObject();
    cJSON_AddStringToObject(res, "testType", "MULTIPLAYER");
    cJSON_AddStringToObject(res, "title", r->room_name);
    cJSON_AddStringToObject(res, "roomCode", r->room_code);
    cJSON_AddNumberToObject(res, "score", score);
    cJSON_AddNumberToObject(res, "correctCount", correct_count);
    cJSON_AddNumberToObject(res, "totalQuestions", total_q);
    cJSON_AddNumberToObject(res, "timeSpentSeconds", actual_time_spent);
    cJSON_AddNumberToObject(res, "cheatCount", cheats);
    cJSON_AddBoolToObject(res, "earlySubmission", is_early);
    cJSON_AddItemToObject(res, "reviews", review_arr);

    if (notify_others) {
        char notice[128];
        snprintf(notice, sizeof(notice), "{\"username\":\"%s\"}", username);
        for (int i = 0; i < r->participant_count; i++) {
            if (r->participants[i].socket_fd > 0 && strcasecmp(r->participants[i].username, username) != 0) {
                send_packet(r->participants[i].socket_fd, OP_EVENT_PARTICIPANT_SUBMITTED, STATUS_OK, notice);
            }
        }
    }

    // Auto-finish room when all participants have submitted
    bool all_submitted = true;
    for (int i = 0; i < r->participant_count; i++) {
        if (!r->participants[i].is_submitted) {
            all_submitted = false;
            break;
        }
    }
    if (all_submitted && strcmp(r->status, "IN_PROGRESS") == 0) {
        strcpy(r->status, "FINISHED");
        r->is_timer_running = false;
        printf("[ROOM] All participants submitted in room %s. Room marked FINISHED.\n", r->room_code);
    }

    return res;
}

bool room_record_cheat_alert(const char *room_code, const char *username, const char *reason,
                             int *out_warning_count, bool *out_auto_submitted) {
    if (out_warning_count) *out_warning_count = 0;
    if (out_auto_submitted) *out_auto_submitted = false;
    if (!room_code || strlen(room_code) == 0 || !username) return false;

    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r || strcmp(r->status, "IN_PROGRESS") != 0) {
        pthread_mutex_unlock(&room_mutex);
        return false;
    }

    int p_idx = -1;
    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->participants[i].username, username) == 0) {
            p_idx = i;
            break;
        }
    }
    if (p_idx < 0 || r->participants[p_idx].is_submitted || r->participants[p_idx].is_host) {
        pthread_mutex_unlock(&room_mutex);
        return false;
    }

    time_t now = time(NULL);
    if (r->participants[p_idx].last_cheat_at != 0 && (now - r->participants[p_idx].last_cheat_at) < 1) {
        if (out_warning_count) *out_warning_count = r->participants[p_idx].cheat_warnings;
        pthread_mutex_unlock(&room_mutex);
        return false;
    }

    r->participants[p_idx].cheat_warnings++;
    r->participants[p_idx].last_cheat_at = now;
    int warnings = r->participants[p_idx].cheat_warnings;
    bool should_auto_submit = (warnings >= MAX_CHEAT_WARNINGS);

    if (out_warning_count) *out_warning_count = warnings;
    if (out_auto_submitted) *out_auto_submitted = should_auto_submit;

    cJSON *evt = cJSON_CreateObject();
    cJSON_AddStringToObject(evt, "roomCode", r->room_code);
    cJSON_AddStringToObject(evt, "username", r->participants[p_idx].username);
    cJSON_AddStringToObject(evt, "displayName", r->participants[p_idx].display_name);
    cJSON_AddStringToObject(evt, "reason", reason ? reason : "WINDOW_FOCUS_LOST");
    cJSON_AddNumberToObject(evt, "warningCount", warnings);
    cJSON_AddNumberToObject(evt, "maxWarnings", MAX_CHEAT_WARNINGS);
    cJSON_AddBoolToObject(evt, "autoSubmitted", should_auto_submit);
    char *evt_json = cJSON_PrintUnformatted(evt);
    cJSON_Delete(evt);

    int student_fd = r->participants[p_idx].socket_fd;
    for (int i = 0; i < r->participant_count; i++) {
        int fd = r->participants[i].socket_fd;
        if (fd <= 0) continue;
        if (i == p_idx || r->participants[i].is_host || strcasecmp(r->participants[i].role, "ADMIN") == 0) {
            send_packet(fd, OP_EVENT_CHEAT_ALERT, STATUS_OK, evt_json);
        }
    }
    free(evt_json);

    if (should_auto_submit) {
        cJSON *res = grade_participant_locked(r, p_idx, true, true);
        if (res) {
            cJSON_AddBoolToObject(res, "autoSubmittedByCheat", true);
            if (student_fd > 0) {
                char *res_str = cJSON_PrintUnformatted(res);
                send_ok(student_fd, OP_EXAM_RESULT_RES, res_str);
                free(res_str);
            }
            cJSON_Delete(res);
        }
    }

    pthread_mutex_unlock(&room_mutex);
    return true;
}

bool room_host_end_exam(const char *room_code, const char *requester_username, bool is_admin, char **out_error) {
    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Room not found!");
        return false;
    }
    if (!is_admin && (!requester_username || strcasecmp(r->host_username, requester_username) != 0)) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Only host or ADMIN can end the exam!");
        return false;
    }
    if (strcmp(r->status, "IN_PROGRESS") != 0) {
        pthread_mutex_unlock(&room_mutex);
        if (out_error) *out_error = strdup("Exam is not currently in progress!");
        return false;
    }

    strcpy(r->status, "FINISHED");
    r->is_timer_running = false;

    for (int i = 0; i < r->participant_count; i++) {
        if (r->participants[i].socket_fd > 0 && r->participants[i].is_connected) {
            if (!r->participants[i].is_submitted) {
                send_packet(r->participants[i].socket_fd, OP_EVENT_EXAM_ENDED, STATUS_OK,
                            "{\"message\":\"Host ended the exam!\",\"endedByHost\":true}");
            }
        } else if (!r->participants[i].is_submitted) {
            cJSON *auto_res = grade_participant_locked(r, i, false, false);
            if (auto_res) cJSON_Delete(auto_res);
        }
    }

    pthread_mutex_unlock(&room_mutex);
    return true;
}

cJSON* room_grade_student(const char *room_code, const char *username, int time_spent, bool is_early, uint16_t *out_status) {
    (void)time_spent;
    if (out_status) *out_status = STATUS_SERVER_ERROR;

    pthread_mutex_lock(&room_mutex);
    ExamRoom *r = room_get(room_code);
    if (!r) {
        pthread_mutex_unlock(&room_mutex);
        if (out_status) *out_status = STATUS_NOT_FOUND;
        return NULL;
    }

    if (strcmp(r->status, "NOT_STARTED") == 0) {
        pthread_mutex_unlock(&room_mutex);
        if (out_status) *out_status = STATUS_BAD_REQUEST;
        return NULL;
    }

    // Check participant and prevent double-submission
    int p_idx = -1;
    for (int i = 0; i < r->participant_count; i++) {
        if (strcasecmp(r->participants[i].username, username) == 0) {
            p_idx = i;
            break;
        }
    }
    if (p_idx < 0) {
        pthread_mutex_unlock(&room_mutex);
        if (out_status) *out_status = STATUS_FORBIDDEN;
        return NULL;
    }
    if (r->participants[p_idx].is_submitted) {
        pthread_mutex_unlock(&room_mutex);
        if (out_status) *out_status = STATUS_EXAM_ALREADY_SUBMITTED;
        return NULL;
    }

    cJSON *res = grade_participant_locked(r, p_idx, is_early, true);
    if (out_status) *out_status = res ? STATUS_OK : STATUS_SERVER_ERROR;
    pthread_mutex_unlock(&room_mutex);
    return res;
}
