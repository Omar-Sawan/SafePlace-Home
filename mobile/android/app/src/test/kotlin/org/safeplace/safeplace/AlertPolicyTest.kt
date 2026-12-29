package org.safeplace.safeplace

import org.junit.Assert.*
import org.junit.Test

class AlertPolicyTest {
    @Test fun firstAlertAndMinuteReminder() {
        assertTrue(AlertPolicy.shouldNotify(100000, 0, false))
        assertFalse(AlertPolicy.shouldNotify(159999, 100000, false))
        assertTrue(AlertPolicy.shouldNotify(160000, 100000, false))
    }
    @Test fun queuedConfirmationSuppressesReminders() {
        assertFalse(AlertPolicy.shouldNotify(999999, 0, true))
    }
    @Test fun onlyHazardStartsCreateNotifications() {
        assertTrue(AlertPolicy.isHazard("gas_detected", "started"))
        assertTrue(AlertPolicy.isHazard("suspected_earthquake", "start"))
        assertTrue(AlertPolicy.isHazard("tilt_threshold_exceeded", "active"))
        assertFalse(AlertPolicy.isHazard("gas_detected", "clear"))
        assertFalse(AlertPolicy.isHazard("sensor_fault", "start"))
    }
}
