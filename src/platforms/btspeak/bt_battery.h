/* bt_battery.h -- the device's own battery, for the Braille Lite's gauge (emu_battery): the worker passes it on, so
 * the unit's status menu % says what the BT Speak or BT Braille has.
 *
 * Read from Linux's power_supply class: the first supply whose type is "Battery", that has a capacity and whose scope
 * is not "Device" (a connected Bluetooth keyboard's or headset's battery is listed there too).  Charging
 * is more than 50 mA flowing in (current_now), chosen so that a battery at rest, a few tens of mA either way, is not
 * charging.  The MAX17260's driver reports "Unknown" in status whatever the charger does, so status is read only by a
 * supply that has no current_now ("Charging" is charging).
 */
#ifndef BT_BATTERY_H
#define BT_BATTERY_H

#define BTB_ROOT "/sys/class/power_supply"
#define BTB_CHARGING_UA 50000                /* more than this flowing in is charging (chosen) */

/* root: BTB_ROOT, or a test's folder laid out the same.  1 with *percent (0-100) and *charging; 0 with no battery */
int btb_read(const char *root, int *percent, int *charging);

/* the tests' control (BT_BATTERY_BREAK=status): status read first, as a plain Linux reader would ("Unknown": not
   charging) */
extern int btb_status_break;
/* the tests' control (BT_BATTERY_BREAK=scope): a peripheral's battery taken as the device's */
extern int btb_scope_break;

#endif
