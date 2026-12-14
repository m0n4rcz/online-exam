#include "db.h"
#include "sha256.h"
#include "lib/sqlite3.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <pthread.h>

static sqlite3 *db = NULL;
static pthread_mutex_t db_mutex = PTHREAD_MUTEX_INITIALIZER;

static const char* safe_col_text(sqlite3_stmt *stmt, int col) {
    const char *txt = (const char *)sqlite3_column_text(stmt, col);
    return txt ? txt : "";
}

static const char* normalize_category(const char *cat) {
    if (!cat || strlen(cat) == 0 || strcasecmp(cat, "ALL") == 0) return "ALL";
    if (strcasecmp(cat, "NETWORKING") == 0) return "Computer Networking";
    if (strcasecmp(cat, "DATABASE") == 0) return "Database Systems";
    if (strcasecmp(cat, "OPERATING_SYSTEM") == 0 || strcasecmp(cat, "OS") == 0) return "Operating Systems";
    if (strcasecmp(cat, "DSA") == 0) return "Data Structures & Algorithms";
    if (strcasecmp(cat, "JAVA") == 0) return "Java Core";
    return cat;
}

static bool table_has_column(const char *table, const char *col_name) {
    char pragma[128];
    snprintf(pragma, sizeof(pragma), "PRAGMA table_info(%s);", table);
    sqlite3_stmt *stmt = NULL;
    bool found = false;
    if (sqlite3_prepare_v2(db, pragma, -1, &stmt, NULL) == SQLITE_OK) {
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            const char *name = (const char *)sqlite3_column_text(stmt, 1);
            if (name && strcasecmp(name, col_name) == 0) {
                found = true;
                break;
            }
        }
        sqlite3_finalize(stmt);
    }
    return found;
}

static void migrate_schema(void) {
    if (!table_has_column("questions", "created_by")) {
        sqlite3_exec(db, "ALTER TABLE questions ADD COLUMN created_by TEXT NOT NULL DEFAULT 'system';", NULL, NULL, NULL);
    }
    if (!table_has_column("questions", "is_public")) {
        sqlite3_exec(db, "ALTER TABLE questions ADD COLUMN is_public INTEGER NOT NULL DEFAULT 1;", NULL, NULL, NULL);
    }
    if (!table_has_column("exam_records", "cheat_count")) {
        sqlite3_exec(db, "ALTER TABLE exam_records ADD COLUMN cheat_count INTEGER NOT NULL DEFAULT 0;", NULL, NULL, NULL);
    }
}

static void create_tables_if_not_exist(void) {
    const char *sql_users = 
        "CREATE TABLE IF NOT EXISTS users ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "username TEXT UNIQUE NOT NULL COLLATE NOCASE,"
        "password_hash TEXT NOT NULL,"
        "display_name TEXT NOT NULL,"
        "email TEXT,"
        "role TEXT NOT NULL DEFAULT 'STUDENT',"
        "created_at INTEGER NOT NULL);";

    const char *sql_questions = 
        "CREATE TABLE IF NOT EXISTS questions ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "content TEXT NOT NULL,"
        "option_a TEXT NOT NULL,"
        "option_b TEXT NOT NULL,"
        "option_c TEXT NOT NULL,"
        "option_d TEXT NOT NULL,"
        "correct_option TEXT NOT NULL,"
        "explanation TEXT,"
        "category TEXT NOT NULL,"
        "difficulty TEXT NOT NULL,"
        "created_by TEXT NOT NULL DEFAULT 'system',"
        "is_public INTEGER NOT NULL DEFAULT 1,"
        "created_at INTEGER NOT NULL);";

    const char *sql_records = 
        "CREATE TABLE IF NOT EXISTS exam_records ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "username TEXT NOT NULL COLLATE NOCASE,"
        "test_type TEXT NOT NULL,"
        "title TEXT NOT NULL,"
        "room_code TEXT,"
        "topic TEXT NOT NULL,"
        "difficulty TEXT NOT NULL,"
        "score REAL NOT NULL,"
        "correct_count INTEGER NOT NULL,"
        "total_questions INTEGER NOT NULL,"
        "time_spent_seconds INTEGER NOT NULL,"
        "cheat_count INTEGER NOT NULL DEFAULT 0,"
        "taken_at INTEGER NOT NULL);";

    const char *sql_logs = 
        "CREATE TABLE IF NOT EXISTS activity_logs ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "timestamp INTEGER NOT NULL,"
        "username TEXT COLLATE NOCASE,"
        "action TEXT NOT NULL,"
        "details TEXT,"
        "ip_address TEXT);";

    char *err_msg = NULL;
    sqlite3_exec(db, sql_users, NULL, NULL, &err_msg);
    sqlite3_exec(db, sql_questions, NULL, NULL, &err_msg);
    sqlite3_exec(db, sql_records, NULL, NULL, &err_msg);
    sqlite3_exec(db, sql_logs, NULL, NULL, &err_msg);

    migrate_schema();

    // Performance optimizations
    sqlite3_exec(db, "PRAGMA journal_mode = WAL;", NULL, NULL, NULL);
    sqlite3_exec(db, "PRAGMA synchronous = NORMAL;", NULL, NULL, NULL);
}

static void seed_default_users(void) {
    sqlite3_stmt *stmt;
    if (sqlite3_prepare_v2(db, "SELECT COUNT(*) FROM users;", -1, &stmt, NULL) == SQLITE_OK) {
        if (sqlite3_step(stmt) == SQLITE_ROW && sqlite3_column_int(stmt, 0) == 0) {
            sqlite3_finalize(stmt);

            const char *insert_sql = "INSERT INTO users (username, password_hash, display_name, email, role, created_at) VALUES (?, ?, ?, ?, ?, ?);";
            long long now = (long long)time(NULL) * 1000;

            struct {
                const char *user;
                const char *pass;
                const char *name;
                const char *email;
                const char *role;
            } seed[] = {
                {"admin", "admin123", "System Administrator", "admin@onlineexam.com", "ADMIN"},
                {"teacher01", "teacher123", "Dr. Alice Smith", "alice@exam.edu.vn", "TEACHER"},
                {"student01", "student123", "Nguyen Van A", "nva@sis.hust.edu.vn", "STUDENT"},
                {"student02", "student123", "Tran Thi B", "ttb@sis.hust.edu.vn", "STUDENT"}
            };

            for (int i = 0; i < 4; i++) {
                char *h = hash_password(seed[i].pass);
                sqlite3_stmt *ins;
                if (sqlite3_prepare_v2(db, insert_sql, -1, &ins, NULL) == SQLITE_OK) {
                    sqlite3_bind_text(ins, 1, seed[i].user, -1, SQLITE_STATIC);
                    sqlite3_bind_text(ins, 2, h, -1, SQLITE_STATIC);
                    sqlite3_bind_text(ins, 3, seed[i].name, -1, SQLITE_STATIC);
                    sqlite3_bind_text(ins, 4, seed[i].email, -1, SQLITE_STATIC);
                    sqlite3_bind_text(ins, 5, seed[i].role, -1, SQLITE_STATIC);
                    sqlite3_bind_int64(ins, 6, now);
                    sqlite3_step(ins);
                    sqlite3_finalize(ins);
                }
                free(h);
            }
            printf("[DB] Seeded default users (admin, teacher01, student01, student02)\n");
        } else {
            sqlite3_finalize(stmt);
        }
    }
}

bool db_init(const char *db_path) {
    pthread_mutex_lock(&db_mutex);
    int rc = sqlite3_open(db_path ? db_path : "exam_system.db", &db);
    if (rc != SQLITE_OK) {
        fprintf(stderr, "[DB ERROR] Cannot open database: %s\n", sqlite3_errmsg(db));
        pthread_mutex_unlock(&db_mutex);
        return false;
    }

    create_tables_if_not_exist();
    seed_default_users();
    pthread_mutex_unlock(&db_mutex);
    printf("[DB] SQLite database initialized successfully: %s\n", db_path ? db_path : "exam_system.db");
    return true;
}

void db_close(void) {
    pthread_mutex_lock(&db_mutex);
    if (db) {
        sqlite3_close(db);
        db = NULL;
    }
    pthread_mutex_unlock(&db_mutex);
}

bool db_authenticate_user(const char *username, const char *password, UserProfile *out_user) {
    if (!username || !password || !out_user) return false;
    memset(out_user, 0, sizeof(UserProfile));

    pthread_mutex_lock(&db_mutex);
    sqlite3_stmt *stmt;
    const char *sql = "SELECT id, username, password_hash, display_name, email, role FROM users WHERE username = ? COLLATE NOCASE;";
    
    bool authenticated = false;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, username, -1, SQLITE_STATIC);
        if (sqlite3_step(stmt) == SQLITE_ROW) {
            const char *stored_hash = (const char *)sqlite3_column_text(stmt, 2);
            if (verify_password(password, stored_hash)) {
                out_user->id = sqlite3_column_int(stmt, 0);
                strncpy(out_user->username, (const char *)sqlite3_column_text(stmt, 1), sizeof(out_user->username) - 1);
                strncpy(out_user->display_name, (const char *)sqlite3_column_text(stmt, 3), sizeof(out_user->display_name) - 1);
                const char *email = (const char *)sqlite3_column_text(stmt, 4);
                strncpy(out_user->email, email ? email : "", sizeof(out_user->email) - 1);
                strncpy(out_user->role, (const char *)sqlite3_column_text(stmt, 5), sizeof(out_user->role) - 1);
                authenticated = true;
            }
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return authenticated;
}

bool db_register_user(const char *username, const char *password, const char *display_name, const char *email, char **out_error) {
    if (!username || !password) {
        if (out_error) *out_error = strdup("Username and password are required.");
        return false;
    }

    pthread_mutex_lock(&db_mutex);
    // Check if username already exists
    sqlite3_stmt *check_stmt;
    const char *check_sql = "SELECT id FROM users WHERE username = ? COLLATE NOCASE;";
    if (sqlite3_prepare_v2(db, check_sql, -1, &check_stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(check_stmt, 1, username, -1, SQLITE_STATIC);
        if (sqlite3_step(check_stmt) == SQLITE_ROW) {
            sqlite3_finalize(check_stmt);
            pthread_mutex_unlock(&db_mutex);
            if (out_error) *out_error = strdup("Username already exists!");
            return false;
        }
        sqlite3_finalize(check_stmt);
    }

    char *h = hash_password(password);
    const char *ins_sql = "INSERT INTO users (username, password_hash, display_name, email, role, created_at) VALUES (?, ?, ?, ?, 'STUDENT', ?);";
    sqlite3_stmt *ins_stmt;
    bool success = false;
    if (sqlite3_prepare_v2(db, ins_sql, -1, &ins_stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(ins_stmt, 1, username, -1, SQLITE_STATIC);
        sqlite3_bind_text(ins_stmt, 2, h, -1, SQLITE_STATIC);
        sqlite3_bind_text(ins_stmt, 3, (display_name && strlen(display_name) > 0) ? display_name : username, -1, SQLITE_STATIC);
        sqlite3_bind_text(ins_stmt, 4, email ? email : "", -1, SQLITE_STATIC);
        sqlite3_bind_int64(ins_stmt, 5, (long long)time(NULL) * 1000);
        if (sqlite3_step(ins_stmt) == SQLITE_DONE) {
            success = true;
        }
        sqlite3_finalize(ins_stmt);
    }
    free(h);
    pthread_mutex_unlock(&db_mutex);
    return success;
}

bool db_get_user_profile(const char *username, UserProfile *out_user) {
    if (!username || !out_user) return false;
    memset(out_user, 0, sizeof(UserProfile));
    pthread_mutex_lock(&db_mutex);
    sqlite3_stmt *stmt;
    const char *sql = "SELECT id, username, display_name, email, role FROM users WHERE username = ? COLLATE NOCASE;";
    bool found = false;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, username, -1, SQLITE_STATIC);
        if (sqlite3_step(stmt) == SQLITE_ROW) {
            out_user->id = sqlite3_column_int(stmt, 0);
            strncpy(out_user->username, (const char *)sqlite3_column_text(stmt, 1), sizeof(out_user->username) - 1);
            strncpy(out_user->display_name, (const char *)sqlite3_column_text(stmt, 2), sizeof(out_user->display_name) - 1);
            const char *email = (const char *)sqlite3_column_text(stmt, 3);
            strncpy(out_user->email, email ? email : "", sizeof(out_user->email) - 1);
            strncpy(out_user->role, (const char *)sqlite3_column_text(stmt, 4), sizeof(out_user->role) - 1);
            found = true;
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return found;
}

bool db_update_user_profile(const char *username, const char *display_name, const char *email,
                            const char *current_password, const char *new_password, char **out_error) {
    if (!username || !display_name || strlen(display_name) == 0) {
        if (out_error) *out_error = strdup("Display name is required.");
        return false;
    }

    pthread_mutex_lock(&db_mutex);

    bool change_pwd = (new_password && strlen(new_password) > 0);
    if (change_pwd) {
        if (!current_password || strlen(current_password) == 0) {
            pthread_mutex_unlock(&db_mutex);
            if (out_error) *out_error = strdup("Current password is required to set a new password.");
            return false;
        }
        sqlite3_stmt *chk = NULL;
        bool pwd_ok = false;
        if (sqlite3_prepare_v2(db, "SELECT password_hash FROM users WHERE username = ? COLLATE NOCASE;", -1, &chk, NULL) == SQLITE_OK) {
            sqlite3_bind_text(chk, 1, username, -1, SQLITE_STATIC);
            if (sqlite3_step(chk) == SQLITE_ROW) {
                const char *stored = safe_col_text(chk, 0);
                pwd_ok = verify_password(current_password, stored);
            }
            sqlite3_finalize(chk);
        }
        if (!pwd_ok) {
            pthread_mutex_unlock(&db_mutex);
            if (out_error) *out_error = strdup("Current password is incorrect!");
            return false;
        }

        char *new_hash = hash_password(new_password);
        const char *upd_sql = "UPDATE users SET display_name = ?, email = ?, password_hash = ? WHERE username = ? COLLATE NOCASE;";
        sqlite3_stmt *upd = NULL;
        bool ok = false;
        if (sqlite3_prepare_v2(db, upd_sql, -1, &upd, NULL) == SQLITE_OK) {
            sqlite3_bind_text(upd, 1, display_name, -1, SQLITE_STATIC);
            sqlite3_bind_text(upd, 2, email ? email : "", -1, SQLITE_STATIC);
            sqlite3_bind_text(upd, 3, new_hash, -1, SQLITE_STATIC);
            sqlite3_bind_text(upd, 4, username, -1, SQLITE_STATIC);
            if (sqlite3_step(upd) == SQLITE_DONE) ok = true;
            sqlite3_finalize(upd);
        }
        free(new_hash);
        pthread_mutex_unlock(&db_mutex);
        return ok;
    }

    const char *upd_sql = "UPDATE users SET display_name = ?, email = ? WHERE username = ? COLLATE NOCASE;";
    sqlite3_stmt *upd = NULL;
    bool ok = false;
    if (sqlite3_prepare_v2(db, upd_sql, -1, &upd, NULL) == SQLITE_OK) {
        sqlite3_bind_text(upd, 1, display_name, -1, SQLITE_STATIC);
        sqlite3_bind_text(upd, 2, email ? email : "", -1, SQLITE_STATIC);
        sqlite3_bind_text(upd, 3, username, -1, SQLITE_STATIC);
        if (sqlite3_step(upd) == SQLITE_DONE) ok = true;
        sqlite3_finalize(upd);
    }
    pthread_mutex_unlock(&db_mutex);
    return ok;
}

int db_get_questions_filtered(const char *category, const char *difficulty, int count,
                              const char *author_only, const char *viewer_owner, bool public_only,
                              Question **out_questions) {
    if (count <= 0) count = 5;
    const char *norm_cat = normalize_category(category);
    pthread_mutex_lock(&db_mutex);

    bool filter_cat = (norm_cat && strlen(norm_cat) > 0 && strcasecmp(norm_cat, "ALL") != 0);
    bool filter_diff = (difficulty && strlen(difficulty) > 0 && strcasecmp(difficulty, "ALL") != 0);
    bool filter_author = (author_only && strlen(author_only) > 0);
    bool filter_viewer = (!filter_author && !public_only && viewer_owner && strlen(viewer_owner) > 0);

    char sql[512] =
        "SELECT id, content, option_a, option_b, option_c, option_d, correct_option, "
        "explanation, category, difficulty, COALESCE(created_by, 'system'), COALESCE(is_public, 1) "
        "FROM questions WHERE 1=1";
    if (filter_cat) strncat(sql, " AND category = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
    if (filter_diff) strncat(sql, " AND difficulty = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
    if (filter_author) {
        strncat(sql, " AND created_by = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
    } else if (public_only) {
        strncat(sql, " AND COALESCE(is_public, 1) = 1", sizeof(sql) - strlen(sql) - 1);
    } else if (filter_viewer) {
        strncat(sql, " AND (COALESCE(is_public, 1) = 1 OR created_by = ? COLLATE NOCASE)", sizeof(sql) - strlen(sql) - 1);
    }
    strncat(sql, " ORDER BY RANDOM() LIMIT ?;", sizeof(sql) - strlen(sql) - 1);

    sqlite3_stmt *stmt;
    int fetched = 0;
    Question *list = NULL;

    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        int bind_idx = 1;
        if (filter_cat) sqlite3_bind_text(stmt, bind_idx++, norm_cat, -1, SQLITE_STATIC);
        if (filter_diff) sqlite3_bind_text(stmt, bind_idx++, difficulty, -1, SQLITE_STATIC);
        if (filter_author) sqlite3_bind_text(stmt, bind_idx++, author_only, -1, SQLITE_STATIC);
        else if (filter_viewer) sqlite3_bind_text(stmt, bind_idx++, viewer_owner, -1, SQLITE_STATIC);
        sqlite3_bind_int(stmt, bind_idx, count);

        list = (Question *)calloc((size_t)count, sizeof(Question));
        while (list && sqlite3_step(stmt) == SQLITE_ROW && fetched < count) {
            Question *q = &list[fetched];
            q->id = sqlite3_column_int(stmt, 0);
            strncpy(q->content, safe_col_text(stmt, 1), sizeof(q->content) - 1);
            strncpy(q->option_a, safe_col_text(stmt, 2), sizeof(q->option_a) - 1);
            strncpy(q->option_b, safe_col_text(stmt, 3), sizeof(q->option_b) - 1);
            strncpy(q->option_c, safe_col_text(stmt, 4), sizeof(q->option_c) - 1);
            strncpy(q->option_d, safe_col_text(stmt, 5), sizeof(q->option_d) - 1);
            strncpy(q->correct_option, safe_col_text(stmt, 6), sizeof(q->correct_option) - 1);
            strncpy(q->explanation, safe_col_text(stmt, 7), sizeof(q->explanation) - 1);
            strncpy(q->category, safe_col_text(stmt, 8), sizeof(q->category) - 1);
            strncpy(q->difficulty, safe_col_text(stmt, 9), sizeof(q->difficulty) - 1);
            strncpy(q->created_by, safe_col_text(stmt, 10), sizeof(q->created_by) - 1);
            q->is_public = (sqlite3_column_int(stmt, 11) != 0);
            fetched++;
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);

    *out_questions = list;
    return fetched;
}

int db_get_questions(const char *category, const char *difficulty, int count, Question **out_questions) {
    return db_get_questions_filtered(category, difficulty, count, NULL, NULL, true, out_questions);
}

bool db_get_question_by_id(int question_id, Question *out_q) {
    if (!out_q) return false;
    memset(out_q, 0, sizeof(Question));
    pthread_mutex_lock(&db_mutex);
    sqlite3_stmt *stmt;
    const char *sql =
        "SELECT id, content, option_a, option_b, option_c, option_d, correct_option, "
        "explanation, category, difficulty, COALESCE(created_by, 'system'), COALESCE(is_public, 1) "
        "FROM questions WHERE id = ?;";
    bool found = false;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_int(stmt, 1, question_id);
        if (sqlite3_step(stmt) == SQLITE_ROW) {
            out_q->id = sqlite3_column_int(stmt, 0);
            strncpy(out_q->content, safe_col_text(stmt, 1), sizeof(out_q->content) - 1);
            strncpy(out_q->option_a, safe_col_text(stmt, 2), sizeof(out_q->option_a) - 1);
            strncpy(out_q->option_b, safe_col_text(stmt, 3), sizeof(out_q->option_b) - 1);
            strncpy(out_q->option_c, safe_col_text(stmt, 4), sizeof(out_q->option_c) - 1);
            strncpy(out_q->option_d, safe_col_text(stmt, 5), sizeof(out_q->option_d) - 1);
            strncpy(out_q->correct_option, safe_col_text(stmt, 6), sizeof(out_q->correct_option) - 1);
            strncpy(out_q->explanation, safe_col_text(stmt, 7), sizeof(out_q->explanation) - 1);
            strncpy(out_q->category, safe_col_text(stmt, 8), sizeof(out_q->category) - 1);
            strncpy(out_q->difficulty, safe_col_text(stmt, 9), sizeof(out_q->difficulty) - 1);
            strncpy(out_q->created_by, safe_col_text(stmt, 10), sizeof(out_q->created_by) - 1);
            out_q->is_public = (sqlite3_column_int(stmt, 11) != 0);
            found = true;
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return found;
}

bool db_save_exam_record_ex(const char *username, const char *test_type, const char *title,
                            const char *room_code, const char *topic, const char *difficulty,
                            double score, int correct_count, int total_questions,
                            int time_spent_seconds, int cheat_count) {
    pthread_mutex_lock(&db_mutex);
    const char *sql =
        "INSERT INTO exam_records (username, test_type, title, room_code, topic, difficulty, "
        "score, correct_count, total_questions, time_spent_seconds, cheat_count, taken_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);";
    sqlite3_stmt *stmt;
    bool success = false;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, username, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 2, test_type ? test_type : "SOLO", -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 3, title ? title : "Exam Record", -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 4, room_code ? room_code : "", -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 5, topic ? topic : "General", -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 6, difficulty ? difficulty : "MEDIUM", -1, SQLITE_STATIC);
        sqlite3_bind_double(stmt, 7, score);
        sqlite3_bind_int(stmt, 8, correct_count);
        sqlite3_bind_int(stmt, 9, total_questions);
        sqlite3_bind_int(stmt, 10, time_spent_seconds);
        sqlite3_bind_int(stmt, 11, cheat_count);
        sqlite3_bind_int64(stmt, 12, (long long)time(NULL) * 1000);
        if (sqlite3_step(stmt) == SQLITE_DONE) {
            success = true;
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return success;
}

bool db_save_exam_record(const char *username, const char *test_type, const char *title,
                         const char *room_code, const char *topic, const char *difficulty,
                         double score, int correct_count, int total_questions, int time_spent_seconds) {
    return db_save_exam_record_ex(username, test_type, title, room_code, topic, difficulty,
                                  score, correct_count, total_questions, time_spent_seconds, 0);
}

cJSON* db_get_user_history(const char *username) {
    pthread_mutex_lock(&db_mutex);
    cJSON *arr = cJSON_CreateArray();
    const char *sql =
        "SELECT id, username, test_type, title, room_code, topic, difficulty, score, "
        "correct_count, total_questions, time_spent_seconds, COALESCE(cheat_count, 0), taken_at "
        "FROM exam_records WHERE username = ? COLLATE NOCASE ORDER BY taken_at DESC;";
    sqlite3_stmt *stmt;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, username, -1, SQLITE_STATIC);
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            cJSON *item = cJSON_CreateObject();
            cJSON_AddNumberToObject(item, "id", sqlite3_column_int(stmt, 0));
            cJSON_AddStringToObject(item, "username", safe_col_text(stmt, 1));
            cJSON_AddStringToObject(item, "testType", safe_col_text(stmt, 2));
            cJSON_AddStringToObject(item, "title", safe_col_text(stmt, 3));
            cJSON_AddStringToObject(item, "roomCode", safe_col_text(stmt, 4));
            cJSON_AddStringToObject(item, "topic", safe_col_text(stmt, 5));
            cJSON_AddStringToObject(item, "difficulty", safe_col_text(stmt, 6));
            cJSON_AddNumberToObject(item, "score", sqlite3_column_double(stmt, 7));
            cJSON_AddNumberToObject(item, "correctCount", sqlite3_column_int(stmt, 8));
            cJSON_AddNumberToObject(item, "totalQuestions", sqlite3_column_int(stmt, 9));
            cJSON_AddNumberToObject(item, "timeSpentSeconds", sqlite3_column_int(stmt, 10));
            cJSON_AddNumberToObject(item, "cheatCount", sqlite3_column_int(stmt, 11));
            cJSON_AddNumberToObject(item, "takenAt", (double)sqlite3_column_int64(stmt, 12));
            cJSON_AddItemToArray(arr, item);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

cJSON* db_get_user_stats(const char *username) {
    pthread_mutex_lock(&db_mutex);
    cJSON *obj = cJSON_CreateObject();
    cJSON_AddStringToObject(obj, "username", username);

    const char *sql = "SELECT COUNT(*), AVG(score), SUM(correct_count), SUM(total_questions), MAX(score) FROM exam_records WHERE username = ? COLLATE NOCASE;";
    sqlite3_stmt *stmt;
    int total_exams = 0;
    double avg_score = 0.0;
    int total_correct = 0;
    int total_q = 0;
    double max_score = 0.0;

    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, username, -1, SQLITE_STATIC);
        if (sqlite3_step(stmt) == SQLITE_ROW) {
            total_exams = sqlite3_column_int(stmt, 0);
            avg_score = sqlite3_column_double(stmt, 1);
            total_correct = sqlite3_column_int(stmt, 2);
            total_q = sqlite3_column_int(stmt, 3);
            max_score = sqlite3_column_double(stmt, 4);
        }
        sqlite3_finalize(stmt);
    }

    cJSON_AddNumberToObject(obj, "totalExamsTaken", total_exams);
    cJSON_AddNumberToObject(obj, "averageScore", avg_score);
    cJSON_AddNumberToObject(obj, "highestScore", max_score);
    cJSON_AddNumberToObject(obj, "totalCorrectAnswers", total_correct);
    cJSON_AddNumberToObject(obj, "totalQuestionsAnswered", total_q);
    double accuracy = (total_q > 0) ? ((double)total_correct / total_q) * 100.0 : 0.0;
    cJSON_AddNumberToObject(obj, "overallAccuracyPercentage", accuracy);

    // Score trend
    cJSON *trend_arr = cJSON_CreateArray();
    const char *trend_sql = "SELECT title, score FROM exam_records WHERE username = ? COLLATE NOCASE ORDER BY taken_at ASC LIMIT 10;";
    if (sqlite3_prepare_v2(db, trend_sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, username, -1, SQLITE_STATIC);
        int idx = 1;
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            cJSON *pt = cJSON_CreateObject();
            cJSON_AddNumberToObject(pt, "testIndex", idx++);
            cJSON_AddStringToObject(pt, "testLabel", (const char*)sqlite3_column_text(stmt, 0));
            double s = sqlite3_column_double(stmt, 1);
            cJSON_AddNumberToObject(pt, "score", s);
            cJSON_AddNumberToObject(pt, "accuracy", s * 10.0);
            cJSON_AddItemToArray(trend_arr, pt);
        }
        sqlite3_finalize(stmt);
    }
    cJSON_AddItemToObject(obj, "scoreTrend", trend_arr);

    pthread_mutex_unlock(&db_mutex);
    return obj;
}

cJSON* db_get_leaderboard(const char *topic) {
    const char *norm_topic = normalize_category(topic);
    pthread_mutex_lock(&db_mutex);
    cJSON *arr = cJSON_CreateArray();

    bool filter_topic = (norm_topic && strlen(norm_topic) > 0 && strcasecmp(norm_topic, "ALL") != 0);
    const char *sql = filter_topic
        ? "SELECT u.username, u.display_name, COUNT(r.id), AVG(r.score), MAX(r.score) "
          "FROM users u JOIN exam_records r ON u.username = r.username "
          "WHERE r.topic = ? COLLATE NOCASE "
          "GROUP BY u.username ORDER BY MAX(r.score) DESC, AVG(r.score) DESC LIMIT 20;"
        : "SELECT u.username, u.display_name, COUNT(r.id), AVG(r.score), MAX(r.score) "
          "FROM users u JOIN exam_records r ON u.username = r.username "
          "GROUP BY u.username ORDER BY MAX(r.score) DESC, AVG(r.score) DESC LIMIT 20;";

    sqlite3_stmt *stmt;
    int rank = 1;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        if (filter_topic) {
            sqlite3_bind_text(stmt, 1, norm_topic, -1, SQLITE_STATIC);
        }
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            cJSON *item = cJSON_CreateObject();
            cJSON_AddNumberToObject(item, "rank", rank++);
            cJSON_AddStringToObject(item, "username", safe_col_text(stmt, 0));
            cJSON_AddStringToObject(item, "displayName", safe_col_text(stmt, 1));
            cJSON_AddNumberToObject(item, "examsTaken", sqlite3_column_int(stmt, 2));
            cJSON_AddNumberToObject(item, "averageScore", sqlite3_column_double(stmt, 3));
            cJSON_AddNumberToObject(item, "highestScore", sqlite3_column_double(stmt, 4));
            cJSON_AddItemToArray(arr, item);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

cJSON* db_get_room_results(const char *room_code, long long min_taken_at) {
    pthread_mutex_lock(&db_mutex);
    cJSON *arr = cJSON_CreateArray();
    if (!room_code || strlen(room_code) == 0) {
        pthread_mutex_unlock(&db_mutex);
        return arr;
    }

    const char *sql =
        "SELECT r.username, COALESCE(u.display_name, r.username), r.score, r.correct_count, "
        "r.total_questions, r.time_spent_seconds, COALESCE(r.cheat_count, 0), r.taken_at "
        "FROM exam_records r LEFT JOIN users u ON r.username = u.username "
        "WHERE r.room_code = ? COLLATE NOCASE AND r.test_type = 'MULTIPLAYER' AND r.taken_at >= ? "
        "ORDER BY r.score DESC, r.time_spent_seconds ASC, r.taken_at ASC;";

    sqlite3_stmt *stmt;
    int rank = 1;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, room_code, -1, SQLITE_STATIC);
        sqlite3_bind_int64(stmt, 2, min_taken_at);
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            cJSON *item = cJSON_CreateObject();
            cJSON_AddNumberToObject(item, "rank", rank++);
            cJSON_AddStringToObject(item, "username", safe_col_text(stmt, 0));
            cJSON_AddStringToObject(item, "displayName", safe_col_text(stmt, 1));
            cJSON_AddNumberToObject(item, "score", sqlite3_column_double(stmt, 2));
            cJSON_AddNumberToObject(item, "correctCount", sqlite3_column_int(stmt, 3));
            cJSON_AddNumberToObject(item, "totalQuestions", sqlite3_column_int(stmt, 4));
            cJSON_AddNumberToObject(item, "timeSpentSeconds", sqlite3_column_int(stmt, 5));
            cJSON_AddNumberToObject(item, "cheatCount", sqlite3_column_int(stmt, 6));
            cJSON_AddNumberToObject(item, "takenAt", (double)sqlite3_column_int64(stmt, 7));
            cJSON_AddItemToArray(arr, item);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

void db_log_activity(const char *username, const char *action, const char *details, const char *ip_address) {
    pthread_mutex_lock(&db_mutex);
    const char *sql = "INSERT INTO activity_logs (timestamp, username, action, details, ip_address) VALUES (?, ?, ?, ?, ?);";
    sqlite3_stmt *stmt;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_int64(stmt, 1, (long long)time(NULL) * 1000);
        sqlite3_bind_text(stmt, 2, username ? username : "ANONYMOUS", -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 3, action ? action : "UNKNOWN", -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 4, details ? details : "", -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 5, ip_address ? ip_address : "127.0.0.1", -1, SQLITE_STATIC);
        sqlite3_step(stmt);
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
}

static cJSON* query_logs_locked(const char *username_filter, int limit) {
    cJSON *arr = cJSON_CreateArray();
    if (limit <= 0) limit = 50;

    const char *sql = (username_filter && strlen(username_filter) > 0)
        ? "SELECT id, timestamp, username, action, details, ip_address FROM activity_logs WHERE username = ? COLLATE NOCASE ORDER BY timestamp DESC LIMIT ?;"
        : "SELECT id, timestamp, username, action, details, ip_address FROM activity_logs ORDER BY timestamp DESC LIMIT ?;";

    sqlite3_stmt *stmt;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        int idx = 1;
        if (username_filter && strlen(username_filter) > 0) {
            sqlite3_bind_text(stmt, idx++, username_filter, -1, SQLITE_STATIC);
        }
        sqlite3_bind_int(stmt, idx, limit);
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            cJSON *item = cJSON_CreateObject();
            cJSON_AddNumberToObject(item, "id", sqlite3_column_int(stmt, 0));
            cJSON_AddNumberToObject(item, "timestamp", (double)sqlite3_column_int64(stmt, 1));
            cJSON_AddStringToObject(item, "username", safe_col_text(stmt, 2));
            cJSON_AddStringToObject(item, "action", safe_col_text(stmt, 3));
            cJSON_AddStringToObject(item, "details", safe_col_text(stmt, 4));
            cJSON_AddStringToObject(item, "ipAddress", safe_col_text(stmt, 5));
            cJSON_AddItemToArray(arr, item);
        }
        sqlite3_finalize(stmt);
    }
    return arr;
}

cJSON* db_get_activity_logs(int limit) {
    pthread_mutex_lock(&db_mutex);
    cJSON *arr = query_logs_locked(NULL, limit);
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

cJSON* db_get_user_activity_logs(const char *username, int limit) {
    pthread_mutex_lock(&db_mutex);
    cJSON *arr = query_logs_locked(username, limit);
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

cJSON* db_get_teacher_activity_logs(const char *teacher_username, int limit) {
    pthread_mutex_lock(&db_mutex);
    cJSON *arr = cJSON_CreateArray();
    if (!teacher_username || strlen(teacher_username) == 0) {
        pthread_mutex_unlock(&db_mutex);
        return arr;
    }
    if (limit <= 0) limit = 100;

    const char *sql =
        "SELECT id, timestamp, username, action, details, ip_address FROM activity_logs "
        "WHERE username = ? COLLATE NOCASE "
        "   OR details IN (SELECT details FROM activity_logs WHERE username = ? COLLATE NOCASE AND action = 'CREATE_ROOM') "
        "   OR (action = 'CHEAT_ALERT' AND EXISTS ("
        "       SELECT 1 FROM activity_logs c "
        "       WHERE c.username = ? COLLATE NOCASE AND c.action = 'CREATE_ROOM' "
        "       AND activity_logs.details LIKE 'Room ' || c.details || ':%'"
        "   )) "
        "ORDER BY timestamp DESC LIMIT ?;";

    sqlite3_stmt *stmt = NULL;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, teacher_username, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 2, teacher_username, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 3, teacher_username, -1, SQLITE_STATIC);
        sqlite3_bind_int(stmt, 4, limit);
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            cJSON *item = cJSON_CreateObject();
            cJSON_AddNumberToObject(item, "id", sqlite3_column_int(stmt, 0));
            cJSON_AddNumberToObject(item, "timestamp", (double)sqlite3_column_int64(stmt, 1));
            cJSON_AddStringToObject(item, "username", safe_col_text(stmt, 2));
            cJSON_AddStringToObject(item, "action", safe_col_text(stmt, 3));
            cJSON_AddStringToObject(item, "details", safe_col_text(stmt, 4));
            cJSON_AddStringToObject(item, "ipAddress", safe_col_text(stmt, 5));
            cJSON_AddItemToArray(arr, item);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

cJSON* db_get_questions_for_management(const char *requester_username, const char *requester_role,
                                       const char *category, const char *difficulty,
                                       bool mine_only, const char *author_filter) {
    bool is_adm = (requester_role && strcasecmp(requester_role, "ADMIN") == 0);
    const char *norm_cat = normalize_category(category);
    bool filter_cat = (norm_cat && strlen(norm_cat) > 0 && strcasecmp(norm_cat, "ALL") != 0);
    bool filter_diff = (difficulty && strlen(difficulty) > 0 && strcasecmp(difficulty, "ALL") != 0);
    bool filter_author = (is_adm && author_filter && strlen(author_filter) > 0);

    pthread_mutex_lock(&db_mutex);
    cJSON *arr = cJSON_CreateArray();

    char sql[768] =
        "SELECT id, content, option_a, option_b, option_c, option_d, correct_option, "
        "explanation, category, difficulty, COALESCE(created_by, 'system'), COALESCE(is_public, 1), created_at "
        "FROM questions WHERE 1=1";

    if (is_adm) {
        if (mine_only && requester_username && strlen(requester_username) > 0) {
            strncat(sql, " AND created_by = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
        } else if (filter_author) {
            strncat(sql, " AND created_by = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
        }
    } else {
        if (mine_only) {
            strncat(sql, " AND created_by = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
        } else {
            strncat(sql, " AND (COALESCE(is_public, 1) = 1 OR created_by = ? COLLATE NOCASE)", sizeof(sql) - strlen(sql) - 1);
        }
    }
    if (filter_cat) strncat(sql, " AND category = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
    if (filter_diff) strncat(sql, " AND difficulty = ? COLLATE NOCASE", sizeof(sql) - strlen(sql) - 1);
    strncat(sql, " ORDER BY id DESC;", sizeof(sql) - strlen(sql) - 1);

    sqlite3_stmt *stmt = NULL;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        int idx = 1;
        if (is_adm) {
            if (mine_only && requester_username && strlen(requester_username) > 0) {
                sqlite3_bind_text(stmt, idx++, requester_username, -1, SQLITE_STATIC);
            } else if (filter_author) {
                sqlite3_bind_text(stmt, idx++, author_filter, -1, SQLITE_STATIC);
            }
        } else {
            sqlite3_bind_text(stmt, idx++, requester_username ? requester_username : "", -1, SQLITE_STATIC);
        }
        if (filter_cat) sqlite3_bind_text(stmt, idx++, norm_cat, -1, SQLITE_STATIC);
        if (filter_diff) sqlite3_bind_text(stmt, idx++, difficulty, -1, SQLITE_STATIC);

        while (sqlite3_step(stmt) == SQLITE_ROW) {
            const char *author = safe_col_text(stmt, 10);
            bool can_edit = is_adm || (requester_username && strcasecmp(author, requester_username) == 0);
            cJSON *item = cJSON_CreateObject();
            cJSON_AddNumberToObject(item, "id", sqlite3_column_int(stmt, 0));
            cJSON_AddStringToObject(item, "content", safe_col_text(stmt, 1));
            cJSON_AddStringToObject(item, "optionA", safe_col_text(stmt, 2));
            cJSON_AddStringToObject(item, "optionB", safe_col_text(stmt, 3));
            cJSON_AddStringToObject(item, "optionC", safe_col_text(stmt, 4));
            cJSON_AddStringToObject(item, "optionD", safe_col_text(stmt, 5));
            cJSON_AddStringToObject(item, "correctOption", safe_col_text(stmt, 6));
            cJSON_AddStringToObject(item, "explanation", safe_col_text(stmt, 7));
            cJSON_AddStringToObject(item, "category", safe_col_text(stmt, 8));
            cJSON_AddStringToObject(item, "difficulty", safe_col_text(stmt, 9));
            cJSON_AddStringToObject(item, "createdBy", author);
            cJSON_AddBoolToObject(item, "isPublic", sqlite3_column_int(stmt, 11) != 0);
            cJSON_AddBoolToObject(item, "canEdit", can_edit);
            cJSON_AddNumberToObject(item, "createdAt", (double)sqlite3_column_int64(stmt, 12));
            cJSON_AddItemToArray(arr, item);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

int db_add_question_returning_id(const Question *q) {
    if (!q) return -1;
    const char *norm_cat = normalize_category(q->category);
    pthread_mutex_lock(&db_mutex);
    const char *sql =
        "INSERT INTO questions (content, option_a, option_b, option_c, option_d, "
        "correct_option, explanation, category, difficulty, created_by, is_public, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);";
    sqlite3_stmt *stmt = NULL;
    int new_id = -1;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, q->content, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 2, q->option_a, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 3, q->option_b, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 4, q->option_c, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 5, q->option_d, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 6, q->correct_option, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 7, q->explanation, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 8, (norm_cat && strcasecmp(norm_cat, "ALL") != 0) ? norm_cat : q->category, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 9, q->difficulty, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 10, strlen(q->created_by) > 0 ? q->created_by : "system", -1, SQLITE_STATIC);
        sqlite3_bind_int(stmt, 11, q->is_public ? 1 : 0);
        sqlite3_bind_int64(stmt, 12, (long long)time(NULL) * 1000);
        if (sqlite3_step(stmt) == SQLITE_DONE) {
            new_id = (int)sqlite3_last_insert_rowid(db);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return new_id;
}

bool db_add_question(const Question *q) {
    return db_add_question_returning_id(q) > 0;
}

bool db_update_question(const Question *q) {
    if (!q || q->id <= 0) return false;
    const char *norm_cat = normalize_category(q->category);
    pthread_mutex_lock(&db_mutex);
    const char *sql =
        "UPDATE questions SET content = ?, option_a = ?, option_b = ?, option_c = ?, option_d = ?, "
        "correct_option = ?, explanation = ?, category = ?, difficulty = ?, is_public = ? "
        "WHERE id = ?;";
    sqlite3_stmt *stmt = NULL;
    bool ok = false;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_text(stmt, 1, q->content, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 2, q->option_a, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 3, q->option_b, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 4, q->option_c, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 5, q->option_d, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 6, q->correct_option, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 7, q->explanation, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 8, (norm_cat && strcasecmp(norm_cat, "ALL") != 0) ? norm_cat : q->category, -1, SQLITE_STATIC);
        sqlite3_bind_text(stmt, 9, q->difficulty, -1, SQLITE_STATIC);
        sqlite3_bind_int(stmt, 10, q->is_public ? 1 : 0);
        sqlite3_bind_int(stmt, 11, q->id);
        if (sqlite3_step(stmt) == SQLITE_DONE) {
            ok = (sqlite3_changes(db) > 0);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return ok;
}

bool db_delete_question(int id) {
    if (id <= 0) return false;
    pthread_mutex_lock(&db_mutex);
    const char *sql = "DELETE FROM questions WHERE id = ?;";
    sqlite3_stmt *stmt = NULL;
    bool ok = false;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        sqlite3_bind_int(stmt, 1, id);
        if (sqlite3_step(stmt) == SQLITE_DONE) {
            ok = (sqlite3_changes(db) > 0);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return ok;
}

cJSON* db_get_all_users_json(void) {
    pthread_mutex_lock(&db_mutex);
    cJSON *arr = cJSON_CreateArray();
    const char *sql = "SELECT id, username, display_name, email, role, created_at FROM users ORDER BY id ASC;";
    sqlite3_stmt *stmt = NULL;
    if (sqlite3_prepare_v2(db, sql, -1, &stmt, NULL) == SQLITE_OK) {
        while (sqlite3_step(stmt) == SQLITE_ROW) {
            cJSON *u = cJSON_CreateObject();
            cJSON_AddNumberToObject(u, "id", sqlite3_column_int(stmt, 0));
            cJSON_AddStringToObject(u, "username", safe_col_text(stmt, 1));
            cJSON_AddStringToObject(u, "displayName", safe_col_text(stmt, 2));
            cJSON_AddStringToObject(u, "email", safe_col_text(stmt, 3));
            cJSON_AddStringToObject(u, "role", safe_col_text(stmt, 4));
            cJSON_AddNumberToObject(u, "createdAt", (double)sqlite3_column_int64(stmt, 5));
            cJSON_AddItemToArray(arr, u);
        }
        sqlite3_finalize(stmt);
    }
    pthread_mutex_unlock(&db_mutex);
    return arr;
}

bool db_set_user_role(const char *username, const char *new_role, char **out_error) {
    if (!username || strlen(username) == 0 || !new_role) {
        if (out_error) *out_error = strdup("Username and role are required.");
        return false;
    }
    const char *canonical_role = NULL;
    if (strcasecmp(new_role, "STUDENT") == 0) canonical_role = "STUDENT";
    else if (strcasecmp(new_role, "TEACHER") == 0) canonical_role = "TEACHER";
    else if (strcasecmp(new_role, "ADMIN") == 0) canonical_role = "ADMIN";
    else {
        if (out_error) *out_error = strdup("Invalid role! Must be STUDENT, TEACHER, or ADMIN.");
        return false;
    }

    pthread_mutex_lock(&db_mutex);
    sqlite3_stmt *chk = NULL;
    bool exists = false;
    if (sqlite3_prepare_v2(db, "SELECT id FROM users WHERE username = ? COLLATE NOCASE;", -1, &chk, NULL) == SQLITE_OK) {
        sqlite3_bind_text(chk, 1, username, -1, SQLITE_STATIC);
        if (sqlite3_step(chk) == SQLITE_ROW) exists = true;
        sqlite3_finalize(chk);
    }
    if (!exists) {
        pthread_mutex_unlock(&db_mutex);
        if (out_error) *out_error = strdup("User not found.");
        return false;
    }

    sqlite3_stmt *upd = NULL;
    bool ok = false;
    if (sqlite3_prepare_v2(db, "UPDATE users SET role = ? WHERE username = ? COLLATE NOCASE;", -1, &upd, NULL) == SQLITE_OK) {
        sqlite3_bind_text(upd, 1, canonical_role, -1, SQLITE_STATIC);
        sqlite3_bind_text(upd, 2, username, -1, SQLITE_STATIC);
        if (sqlite3_step(upd) == SQLITE_DONE) ok = true;
        sqlite3_finalize(upd);
    }
    pthread_mutex_unlock(&db_mutex);
    if (!ok && out_error) *out_error = strdup("Failed to update user role.");
    return ok;
}
