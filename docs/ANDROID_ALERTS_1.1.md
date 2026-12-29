# SafePlace 1.1 - Android alerts and phone responses

## What changed
- Confirm alert in the Android Alerts screen or Android notification. Confirmation is stored on the laptop and stops missed-alert reminders after the next successful poll; it does not reset Raspberry Pi alarms.
- Request help in either place. The app sends a message for the laptop operator; open Alerts and Events > Phone help requests in the laptop dashboard. Messages stay in SQLite across server restarts. No emergency service is called or emailed by this feature.
- User-started native Android background monitoring, a persistent connection notification, sound/vibration channels, lock-screen alerts and reminders approximately every 60 seconds for unconfirmed gas, shaking and tilt starts, even if the hazard has since cleared.
- Notification actions queue locally if delivery fails and retry while monitoring runs. The ongoing notification shows waiting/connection/receipt status. An in-app send failure is shown as unconfirmed: reconnect and retry the same message. Stable request IDs prevent duplicate retries.
- Simulation alerts are visibly marked SIMULATION. Hardware and simulation history stay separate.

## Install BOTH updated parts
1. Stop the old laptop server using its scripts/stop_windows.bat or Ctrl+C in its server window. Keep your old folder as a backup.
2. Extract SafePlace-Windows-x64.zip to a new folder. This Windows package includes Python; no developer SDK is needed. Do not run servers from inside ZIP files.
3. If you want existing settings and logs, while BOTH servers are stopped, copy the old SafePlace/data and SafePlace/config/settings.json into the corresponding new SafePlace folder. Do not share those personal files with friends. Otherwise the new server starts with a fresh simulation setup and pairing code.
4. Run SafePlace/scripts/start_windows.bat. Allow private-network firewall access if Windows asks. Keep the console running. Use the LAN URL and pairing code shown there. The default dashboard is http://localhost:8000 on the laptop.
5. Transfer SafePlace-Android.apk to your Android phone and open it. Allow installation from that source when Android asks. This is version 1.1.0 (2), with the same prototype signing certificate as the previous build, so it can update that installation. Minimum Android version is 7.0 / API 24.
6. Connect laptop and phone to the same local network. Open SafePlace, enter http://LAPTOP_IP:8000 and the pairing code. Re-pair using Change local server if necessary. Never enter localhost as the laptop address on the phone.
7. Open app Settings. Turn Notification sound and Notification vibration on, then tap Start background monitoring and allow notifications. Check for the persistent SafePlace background monitoring notification and a Connected status.
8. In Android app settings, allow notifications, sound and lock-screen visibility. If your phone restricts background use, set SafePlace battery usage to Unrestricted. Also tap Battery optimization settings in SafePlace: choose All apps > SafePlace > Don't optimize where offered. This helps prevent Android Doze from suspending LAN monitoring while locked. Review any manufacturer autostart/background setting. Turn up notification volume and check Do Not Disturb. Test sound is available in SafePlace Settings.

## Phone acceptance test (please perform on your actual phone)
1. On the laptop use simulation mode. Trigger the gas_leak scenario from Settings > Simulation. These are test alerts, not real gas readings.
2. Lock the phone. A SIMULATION hazard notification should arrive while the laptop and Wi-Fi remain available. Wait at least 60 seconds without confirming: a missed/unconfirmed reminder should appear and sound if Android permits the channel sound. Android may group/rate-limit notifications.
3. Expand the notification. Tap Request help (unlock when Android asks), then check the persistent connection status and the laptop Alerts and Events > Phone help requests inbox. It must say logged before treating the request as delivered.
4. Tap Confirm alert. After successful laptop receipt, the hazard notification is removed and reminders stop. The Pi's physical alarm is unchanged.
5. Reset the simulation to normal, trigger a new gas alert, then reset to normal before confirming. The missed start should still be available for review.
6. Disconnect Wi-Fi, tap a notification response, and check the queued status. Restore Wi-Fi; the request should reach the laptop once, then show a receipt. Requests can only retry while monitoring is running.
7. Stop monitoring in app Settings or in the ongoing notification. Start it again to resume. After reboot or force-stop, reopen SafePlace and start/check monitoring.

## Delivery limits
This is local LAN monitoring, not internet push. The laptop server must be running, reachable and receiving Pi data. The service polls about every 3 seconds, subject to network/OS delays. New monitoring initially includes the last 30 seconds; while enabled, it catches unconfirmed starts since monitoring was armed, limited to the most recent 24 hours and 500 unconfirmed events per poll. Changing laptop address/token starts a new monitoring window. Missing network events are recovered only after reconnection. Monitoring uses a wake lock and Wi-Fi lock and consumes battery.

Android notification permissions, channel settings, notification cooldown/rate limits, Do Not Disturb, battery restrictions, device shutdown/force-stop and manufacturer policies can prevent or delay display or sound. This prototype does not bypass those controls. Notification actions may require unlocking. Restart monitoring after a phone reboot. Do not rely on this prototype as your only safety alarm.

There is no native iOS app in these files. iPhone users can continue viewing the local browser dashboard; Android background-service features do not apply to Safari/Chrome on iPhone.

## Verification
Automated verification is recorded in docs/ANDROID_BUILD.md. No Android device was connected to the build computer, so installation, actual sound, vibration and locked-phone behavior require the acceptance test above. No new physical Pi gas test was performed.

Android platform references:
- https://developer.android.com/develop/background-work/services/fgs/service-types
- https://developer.android.com/develop/ui/views/notifications/notification-permission
- https://developer.android.com/develop/ui/views/notifications/channels
