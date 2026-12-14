#include "session.h"
#include <string.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    char username[64];
    char token[64];
    time_t issued_at;
    bool active;
} AuthTokenEntry;

static ClientSession sessions[MAX_SESSIONS];
static AuthTokenEntry auth_tokens[MAX_SESSIONS];
static pthread_mutex_t session_mutex = PTHREAD_MUTEX_INITIALIZER;

void session_manager_init(void) {
    pthread_mutex_lock(&session_mutex);
    memset(sessions, 0, sizeof(sessions));
    memset(auth_tokens, 0, sizeof(auth_tokens));
    for (int i = 0; i < MAX_SESSIONS; i++) {
        sessions[i].socket_fd = -1;
    }
    pthread_mutex_unlock(&session_mutex);
}

ClientSession* session_add(int socket_fd, const char *client_ip) {
    pthread_mutex_lock(&session_mutex);
    ClientSession *slot = NULL;
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (sessions[i].socket_fd == -1) {
            slot = &sessions[i];
            memset(slot, 0, sizeof(ClientSession));
            slot->socket_fd = socket_fd;
            strncpy(slot->client_ip, client_ip ? client_ip : "127.0.0.1", sizeof(slot->client_ip) - 1);
            slot->is_authenticated = false;
            break;
        }
    }
    pthread_mutex_unlock(&session_mutex);
    return slot;
}

void session_remove(int socket_fd) {
    pthread_mutex_lock(&session_mutex);
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (sessions[i].socket_fd == socket_fd) {
            sessions[i].socket_fd = -1;
            sessions[i].is_authenticated = false;
            sessions[i].current_room_code[0] = '\0';
            break;
        }
    }
    pthread_mutex_unlock(&session_mutex);
}

ClientSession* session_get(int socket_fd) {
    pthread_mutex_lock(&session_mutex);
    ClientSession *found = NULL;
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (sessions[i].socket_fd == socket_fd) {
            found = &sessions[i];
            break;
        }
    }
    pthread_mutex_unlock(&session_mutex);
    return found;
}

ClientSession* session_get_by_username(const char *username) {
    if (!username) return NULL;
    pthread_mutex_lock(&session_mutex);
    ClientSession *found = NULL;
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (sessions[i].socket_fd != -1 && sessions[i].is_authenticated) {
            if (strcasecmp(sessions[i].user.username, username) == 0) {
                found = &sessions[i];
                break;
            }
        }
    }
    pthread_mutex_unlock(&session_mutex);
    return found;
}

void session_set_user(int socket_fd, const UserProfile *user) {
    pthread_mutex_lock(&session_mutex);
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (sessions[i].socket_fd == socket_fd) {
            if (user) {
                memcpy(&sessions[i].user, user, sizeof(UserProfile));
                sessions[i].is_authenticated = true;
            } else {
                sessions[i].is_authenticated = false;
            }
            break;
        }
    }
    pthread_mutex_unlock(&session_mutex);
}

void session_set_room(int socket_fd, const char *room_code) {
    pthread_mutex_lock(&session_mutex);
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (sessions[i].socket_fd == socket_fd) {
            if (room_code) {
                strncpy(sessions[i].current_room_code, room_code, sizeof(sessions[i].current_room_code) - 1);
            } else {
                sessions[i].current_room_code[0] = '\0';
            }
            break;
        }
    }
    pthread_mutex_unlock(&session_mutex);
}

void session_update_role_by_username(const char *username, const char *new_role) {
    if (!username || !new_role) return;
    pthread_mutex_lock(&session_mutex);
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (sessions[i].socket_fd != -1 && sessions[i].is_authenticated) {
            if (strcasecmp(sessions[i].user.username, username) == 0) {
                memset(sessions[i].user.role, 0, sizeof(sessions[i].user.role));
                strncpy(sessions[i].user.role, new_role, sizeof(sessions[i].user.role) - 1);
                break;
            }
        }
    }
    pthread_mutex_unlock(&session_mutex);
}

void session_create_token(const char *username, char *out_token, size_t max_len) {
    if (!username || !out_token || max_len < 33) return;
    static const char hex[] = "0123456789abcdef";
    char tok[33];
    unsigned char rnd[16];
    bool have_urandom = false;
#ifndef _WIN32
    FILE *urand = fopen("/dev/urandom", "rb");
    if (urand) {
        if (fread(rnd, 1, sizeof(rnd), urand) == sizeof(rnd)) {
            have_urandom = true;
        }
        fclose(urand);
    }
#endif
    if (have_urandom) {
        for (int i = 0; i < 16; i++) {
            tok[i * 2] = hex[(rnd[i] >> 4) & 0x0F];
            tok[i * 2 + 1] = hex[rnd[i] & 0x0F];
        }
    } else {
        for (int i = 0; i < 32; i++) {
            tok[i] = hex[rand() % 16];
        }
    }
    tok[32] = '\0';

    pthread_mutex_lock(&session_mutex);
    int free_idx = -1;
    int match_idx = -1;
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (auth_tokens[i].active && strcasecmp(auth_tokens[i].username, username) == 0) {
            match_idx = i;
            break;
        }
        if (!auth_tokens[i].active && free_idx == -1) {
            free_idx = i;
        }
    }
    int slot = (match_idx >= 0) ? match_idx : (free_idx >= 0 ? free_idx : 0);
    memset(&auth_tokens[slot], 0, sizeof(AuthTokenEntry));
    strncpy(auth_tokens[slot].username, username, sizeof(auth_tokens[slot].username) - 1);
    strncpy(auth_tokens[slot].token, tok, sizeof(auth_tokens[slot].token) - 1);
    auth_tokens[slot].issued_at = time(NULL);
    auth_tokens[slot].active = true;
    pthread_mutex_unlock(&session_mutex);

    strncpy(out_token, tok, max_len - 1);
    out_token[max_len - 1] = '\0';
}

bool session_verify_token(const char *username, const char *token) {
    if (!username || !token || strlen(token) == 0) return false;
    pthread_mutex_lock(&session_mutex);
    bool valid = false;
    time_t now = time(NULL);
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (auth_tokens[i].active && strcasecmp(auth_tokens[i].username, username) == 0) {
            if (strcmp(auth_tokens[i].token, token) == 0 && (now - auth_tokens[i].issued_at) < 86400) {
                valid = true;
            }
            break;
        }
    }
    pthread_mutex_unlock(&session_mutex);
    return valid;
}

void session_revoke_token(const char *username) {
    if (!username) return;
    pthread_mutex_lock(&session_mutex);
    for (int i = 0; i < MAX_SESSIONS; i++) {
        if (auth_tokens[i].active && strcasecmp(auth_tokens[i].username, username) == 0) {
            memset(&auth_tokens[i], 0, sizeof(AuthTokenEntry));
            break;
        }
    }
    pthread_mutex_unlock(&session_mutex);
}
