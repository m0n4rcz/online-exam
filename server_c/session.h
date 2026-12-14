#ifndef SESSION_H
#define SESSION_H

#include <stdbool.h>
#include <time.h>
#include "db.h"

#ifdef __cplusplus
extern "C" {
#endif

#define MAX_SESSIONS 256

typedef struct {
    int socket_fd;
    char client_ip[64];
    bool is_authenticated;
    UserProfile user;
    char current_room_code[16];

    // Active solo practice session tracking (anti-cheat)
    bool has_active_practice;
    int practice_question_ids[50];
    int practice_question_count;
    time_t practice_start_time;
    int practice_duration_seconds;
} ClientSession;

void session_manager_init(void);
ClientSession* session_add(int socket_fd, const char *client_ip);
void session_remove(int socket_fd);
ClientSession* session_get(int socket_fd);
ClientSession* session_get_by_username(const char *username);
void session_set_user(int socket_fd, const UserProfile *user);
void session_set_room(int socket_fd, const char *room_code);
void session_update_role_by_username(const char *username, const char *new_role);

// Auth token lifecycle for reconnect
void session_create_token(const char *username, char *out_token, size_t max_len);
bool session_verify_token(const char *username, const char *token);
void session_revoke_token(const char *username);

#ifdef __cplusplus
}
#endif

#endif // SESSION_H
