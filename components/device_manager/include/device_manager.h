#pragma once
#include <stdbool.h>
typedef enum { CMD_INVALID, CMD_STATUS, CMD_STOP, CMD_VALIDATE, CMD_RESUME } local_command;
local_command parse_command(const char *line);
int device_init(void);
int latch_read(bool *stopped);
int latch_write(bool stopped);
bool button_down(void);
void indicator(bool active);
