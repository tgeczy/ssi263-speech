/* bt_battery.c -- the device's own battery (see bt_battery.h). */
#include <dirent.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bt_battery.h"

int btb_status_break;
int btb_scope_break;

/* one line of a supply's attribute, its newline dropped; 0 when it has none */
static int attr(const char *root, const char *supply, const char *name, char *out, int cap)
{
    char path[PATH_MAX];
    FILE *f;
    size_t n;
    if (snprintf(path, sizeof path, "%s/%s/%s", root, supply, name) >= (int)sizeof path)
        return 0;
    f = fopen(path, "r");
    if (!f)
        return 0;
    n = fread(out, 1, (size_t)cap - 1, f);
    fclose(f);
    out[n] = 0;
    out[strcspn(out, "\n")] = 0;
    return *out != 0;               /* an empty reading (the gauge in a bad state) is none */
}

int btb_read(const char *root, int *percent, int *charging)
{
    DIR *d = opendir(root);
    struct dirent *e;
    char v[64];
    int found = 0;
    if (!d)
        return 0;
    while (!found && (e = readdir(d))) {
        long cap;
        if (e->d_name[0] == '.' || !attr(root, e->d_name, "type", v, sizeof v) || strcmp(v, "Battery"))
            continue;
        /* a peripheral's battery (a Bluetooth keyboard's or headset's, hid-...-battery) is a Battery too, scope
           "Device": never the device's own, which says "System" or nothing */
        if (!btb_scope_break && attr(root, e->d_name, "scope", v, sizeof v) && !strcmp(v, "Device"))
            continue;
        if (!attr(root, e->d_name, "capacity", v, sizeof v))
            continue;
        cap = strtol(v, NULL, 10);
        *percent = cap < 0 ? 0 : cap > 100 ? 100 : (int)cap;
        if (!btb_status_break && attr(root, e->d_name, "current_now", v, sizeof v))
            *charging = strtol(v, NULL, 10) > BTB_CHARGING_UA;
        else
            *charging = attr(root, e->d_name, "status", v, sizeof v) && !strcmp(v, "Charging");
        found = 1;
    }
    closedir(d);
    return found;
}
