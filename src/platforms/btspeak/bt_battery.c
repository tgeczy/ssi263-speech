/* bt_battery.c -- the device's own battery (see bt_battery.h). */
#include <dirent.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bt_battery.h"

int btb_status_break;
int btb_scope_break;
int btb_current_break;
int btb_level_break;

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

/* a definite status first ("Charging" is charging; "Discharging", "Not charging" and "Full" are not), whatever sign
   the gauge gives its current; the current only where the status says nothing ("Unknown", as the MAX17260's driver
   always does, or none) */
static int is_charging(const char *root, const char *supply)
{
    char st[64], cur[64];
    int has_status = attr(root, supply, "status", st, sizeof st);
    int has_current = !btb_status_break && attr(root, supply, "current_now", cur, sizeof cur);
    int definite = has_status && strcmp(st, "Unknown") != 0;
    if (has_current && (!definite || btb_current_break))
        return strtol(cur, NULL, 10) > BTB_CHARGING_UA;
    return has_status && !strcmp(st, "Charging");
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
        *charging = is_charging(root, e->d_name);
        found = 1;
    }
    closedir(d);
    return found;
}

/* The BT Speak's battery: none in the power supply class (its gauge is an ADC on SPI that its power-monitor service
   reads), only the file that service writes each minute and at each charger change, "84%" or "84%, charging" -- that
   word translated (gettext), so anything after the % is charging.  The service rewrites the file in place, so a read
   can find it empty or cut short: that is no reading, and the unit keeps what it had. */
int btb_read_level(const char *path, int *percent, int *charging)
{
    char v[64], *end;
    long cap;
    FILE *f = fopen(path, "r");
    size_t n;
    if (!f)
        return 0;
    n = fread(v, 1, sizeof v - 1, f);
    fclose(f);
    v[n] = 0;
    if (v[0] < '0' || v[0] > '9')
        return 0;
    cap = strtol(v, &end, 10);
    if (*end != '%')
        return 0;
    end++;
    *percent = cap > 100 ? 100 : (int)cap;
    *charging = end[strspn(end, " \t\r\n")] != 0;
    return 1;
}

int btb_read_device(const char *root, const char *level, int *percent, int *charging)
{
    if (btb_read(root, percent, charging))
        return 1;
    return !btb_level_break && btb_read_level(level, percent, charging);
}
