package org.safeplace.safeplace

/** Pure policy shared with JVM tests; no phone or server side effects here. */
object AlertPolicy {
    const val REMINDER_MS = 60_000L
    const val MAX_AGE_MS = 24 * 60 * 60 * 1000L
    val hazardTypes = setOf("gas_detected", "suspected_earthquake", "tilt_threshold_exceeded")
    fun shouldNotify(now: Long, last: Long, pendingConfirmation: Boolean): Boolean =
        !pendingConfirmation && (last == 0L || now - last >= REMINDER_MS)
    fun isHazard(type: String, state: String): Boolean =
        type in hazardTypes && state in setOf("start", "started", "active")
}
