#include "device_manager.h"
#include <string.h>
local_command parse_command(const char *line) {
    if (!strcmp(line, "status"))
        return CMD_STATUS;
    if (!strcmp(line, "stop"))
        return CMD_STOP;
    if (!strcmp(line, "validate"))
        return CMD_VALIDATE;
    if (!strcmp(line, "resume"))
        return CMD_RESUME;
    return CMD_INVALID;
}
