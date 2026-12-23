/* test_bt_battery.c -- the device's battery as the worker reads it (bt_battery.h), from power_supply folders made
 * here: a BT Braille's MAX17260 (its driver says "Unknown" in status whatever the charger does, so charging is its
 * current), a gauge whose current has the other sign (its definite status believed), a Bluetooth keyboard's battery
 * (scope Device: never the device's), a battery with status only, a mains supply alone, and the odd readings; then the
 * BT Speak's, which has no power_supply battery at all: its power monitor's battery-level file ("84%", "84%, charging"
 * and that word translated), read only where the power supply class has no battery.
 *
 *   test_bt_battery
 *
 * Must fail: BT_BATTERY_BREAK=status, status alone, "Unknown" read as not charging (btb_status_break): the BT Braille
 * on its charger reads as not charging.  BT_BATTERY_BREAK=current, the current believed before a definite status
 * (btb_current_break): the gauge of the other sign reads as charging while it drains.  BT_BATTERY_BREAK=scope, a
 * peripheral's battery taken (btb_scope_break): the keyboard's alone is read as the device's.  BT_BATTERY_BREAK=level,
 * the power supply class alone, as #92 read it (btb_level_break): the BT Speak has no battery.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bt_battery.h"

static int failures;
static char root[256];                       /* a power_supply folder of the test's own (mkdtemp) */
static char level[300];                      /* a battery-level file of the test's own, beside it */

static void check(const char *name, int ok, const char *detail)
{
    printf("%-4s %-44s %s\n", ok ? "ok" : "FAIL", name, detail);
    failures += !ok;
}

static void put(const char *supply, const char *name, const char *value)
{
    char path[512];
    FILE *f;
    snprintf(path, sizeof path, "%s/%s", root, supply);
    mkdir(path, 0700);
    snprintf(path, sizeof path, "%s/%s/%s", root, supply, name);
    f = fopen(path, "w");
    if (f) {
        fprintf(f, "%s\n", value);
        fclose(f);
    }
}

static void clear(void)
{
    char cmd[300];
    snprintf(cmd, sizeof cmd, "rm -rf '%s'/*", root);
    if (system(cmd)) {}
}

/* the BT Speak's battery-level file, as its power monitor writes it */
static void write_level(const char *text)
{
    FILE *f = fopen(level, "w");
    if (f) {
        fputs(text, f);
        fclose(f);
    }
}

/* one supply's folder as laid out, then what btb_read gives */
static void expect(const char *name, int found, int percent, int charging)
{
    char d[96];
    int p = -1, c = -1, f = btb_read_device(root, level, &p, &c);
    if (f)
        snprintf(d, sizeof d, "%d%%, %s", p, c ? "charging" : "not charging");
    else
        snprintf(d, sizeof d, "no battery");
    check(name, f == found && (!found || (p == percent && c == charging)), d);
}

int main(void)
{
    const char *brk = getenv("BT_BATTERY_BREAK"), *tmp = getenv("TMPDIR");
    btb_status_break = brk && !strcmp(brk, "status");
    btb_scope_break = brk && !strcmp(brk, "scope");
    btb_current_break = brk && !strcmp(brk, "current");
    btb_level_break = brk && !strcmp(brk, "level");
    snprintf(root, sizeof root, "%s/test_bt_battery.XXXXXX", tmp && *tmp ? tmp : "/tmp");
    if (!mkdtemp(root)) {
        printf("FAIL cannot make a folder under %s\n", tmp && *tmp ? tmp : "/tmp");
        return 1;
    }
    snprintf(level, sizeof level, "%s.level", root);

    /* the BT Braille's gauge, as /sys/class/power_supply/max170xx_battery reads on the device */
    put("max170xx_battery", "type", "Battery");
    put("max170xx_battery", "status", "Unknown");
    put("max170xx_battery", "capacity", "99");
    put("max170xx_battery", "current_now", "312500");
    expect("BT Braille on its charger", 1, 99, 1);
    put("max170xx_battery", "current_now", "-187500");
    put("max170xx_battery", "capacity", "41");
    expect("BT Braille on its battery", 1, 41, 0);
    put("max170xx_battery", "current_now", "31250");
    expect("BT Braille at rest (under 50 mA in)", 1, 41, 0);
    put("max170xx_battery", "capacity", "");
    expect("an empty capacity (the gauge's bad state)", 0, 0, 0);
    clear();

    /* a gauge whose current flows the other way round (out is positive), with a definite status: the status holds */
    put("BAT1", "type", "Battery");
    put("BAT1", "capacity", "62");
    put("BAT1", "status", "Discharging");
    put("BAT1", "current_now", "450000");
    expect("Discharging, current the other sign", 1, 62, 0);
    put("BAT1", "status", "Charging");
    put("BAT1", "current_now", "-450000");
    expect("Charging, current the other sign", 1, 62, 1);
    put("BAT1", "status", "Not charging");
    put("BAT1", "current_now", "450000");
    expect("Not charging, current the other sign", 1, 62, 0);
    clear();

    /* a Bluetooth keyboard's battery (scope Device): never the device's, alone or beside it, whatever the order the
       folder lists them in */
    put("hid-00:11:22:33:44:55-battery", "type", "Battery");
    put("hid-00:11:22:33:44:55-battery", "scope", "Device");
    put("hid-00:11:22:33:44:55-battery", "capacity", "20");
    put("hid-00:11:22:33:44:55-battery", "status", "Discharging");
    expect("a Bluetooth keyboard's battery alone", 0, 0, 0);
    put("max170xx_battery", "type", "Battery");
    put("max170xx_battery", "scope", "System");
    put("max170xx_battery", "capacity", "73");
    put("max170xx_battery", "current_now", "-690937");
    expect("the device's beside a keyboard's", 1, 73, 0);
    clear();

    /* a battery with status only (no current_now), beside a mains supply */
    put("AC", "type", "Mains");
    put("AC", "online", "1");
    expect("a mains supply alone", 0, 0, 0);
    put("BAT0", "type", "Battery");
    put("BAT0", "capacity", "104");
    put("BAT0", "status", "Charging");
    expect("status only: Charging; over 100 is 100", 1, 100, 1);
    put("BAT0", "status", "Full");
    put("BAT0", "capacity", "100");
    expect("status only: Full", 1, 100, 0);
    clear();

    /* the BT Speak: no battery in the power supply class (its gauge is an ADC its power-monitor service reads), only
       the file that service writes, /var/lib/BTSpeak/battery-level, as read on the device */
    write_level("84%\n");
    expect("BT Speak on its battery", 1, 84, 0);
    write_level("84%, charging\n");
    expect("BT Speak on its charger", 1, 84, 1);
    write_level("37%, en charge\n");
    expect("BT Speak on its charger, the word translated", 1, 37, 1);
    write_level("");
    expect("BT Speak's file as it is rewritten (empty)", 0, 0, 0);
    write_level("84");
    expect("BT Speak's file cut short (no %)", 0, 0, 0);
    write_level("100%\n");
    put("max170xx_battery", "type", "Battery");
    put("max170xx_battery", "status", "Unknown");
    put("max170xx_battery", "capacity", "52");
    put("max170xx_battery", "current_now", "-187500");
    expect("a power_supply battery before the file", 1, 52, 0);
    clear();
    unlink(level);

    rmdir(root);
    expect("no power_supply folder", 0, 0, 0);
    printf("%s\n", failures ? "FAILED" : "all passed");
    return failures ? 1 : 0;
}
