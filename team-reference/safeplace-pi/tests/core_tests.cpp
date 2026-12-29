#include "safeplace.hpp"
#include <cassert>
#include <iostream>
#include <limits>
#include <unistd.h>

using namespace sp;
int main() {
    Config c("config/safeplace.conf");
    // Hysteresis + dwell, including invalid samples during an active hazard.
    Latch l(2, 1, 2, 3);
    assert(!l.update(0, 3));
    assert(!l.update(1, 3));
    assert(l.update(2, 3).value());
    assert(!l.update(3, std::nullopt));
    assert(l.active());
    assert(!l.update(4, 0));
    assert(!l.update(6, 0));
    assert(!l.update(7, 0).value());
    assert(!l.active());
    Latch interrupted(2, 1, 2, 3);
    interrupted.update(0, 3);
    interrupted.update(1, std::nullopt);
    interrupted.update(2, 3);
    assert(!interrupted.active());
    interrupted.update(4, 3);
    assert(interrupted.active());
    // Installation-relative vector angle works for arbitrary mounting direction.
    assert(std::abs(angle({1, 0, 0}, {0, 0, 1}) - 90) < 1e-6);
    assert(std::abs(angle({0, 0, 1}, {0, 0, 1})) < 1e-6);
    Calibration cal;
    cal.valid = true;
    cal.gas_v = .4;
    cal.gravity = {0, 0, 1};
    Engine normal(c, cal);
    for (int i = 0; i < 1000; i++) {
        double t = i * .01;
        normal.accel(t, {0, 0, 1});
        normal.gas(t, .4);
        normal.update(t, true, true, true);
    }
    auto f = normal.frame();
    assert(f.tilt_valid && f.tilt_deg < 1e-5 && !f.gas_alarm && !f.shaking_alarm && !f.tilt_alarm);
    // Stationary inclination exceeding threshold becomes a tilt event.
    Engine tilted(c, cal);
    double r = 8 * std::acos(-1.0) / 180;
    for (int i = 0; i < 1500; i++) {
        double t = i * .01;
        tilted.accel(t, {std::sin(r), 0, std::cos(r)});
        tilted.gas(t, .4);
        tilted.update(t, true, true, true);
    }
    assert(tilted.frame().tilt_alarm);
    // Without a reference, tilt cannot silently zero itself or claim readiness.
    Engine uncal(c, Calibration{});
    for (int i = 0; i < 1000; i++) {
        double t = i * .01;
        uncal.accel(t, {0, 0, 1});
        uncal.update(t, false, true, false);
    }
    assert(!uncal.frame().tilt_valid && !uncal.frame().tilt_alarm);
    // Sustained shaking triggers the distinct suspected-earthquake event.
    Engine shaking(c, cal);
    bool saw = false;
    for (int i = 0; i < 1000; i++) {
        double t = i * .01;
        shaking.accel(t, {.2 * std::sin(t * 50), .15 * std::sin(t * 70), 1});
        for (auto &e : shaking.update(t, false, true, false))
            if (e.type == "suspected_earthquake" && e.state == "started")
                saw = true;
    }
    assert(saw && !shaking.frame().tilt_valid);
    // Real elapsed-time gaps remain invalid; only the simulator clock changes.
    normal.accel(10.5, {0, 0, 1});
    normal.update(10.5, false, true, false);
    assert(!normal.frame().tilt_valid && std::isnan(normal.frame().vibration_rms_g));
    for (int i = 1; i <= 450; i++) {
        double t = 10.5 + i * .01;
        normal.accel(t, {0, 0, 1});
        normal.update(t, false, true, false);
    }
    assert(normal.frame().tilt_valid);
    // A fault must not clear a previously active alarm; restart restoration too.
    tilted.update(20, false, false, false);
    assert(tilted.frame().tilt_alarm && !tilted.frame().tilt_valid);
    Engine restored(c, cal);
    restored.restore(true, true, true);
    restored.update(0, false, false, false);
    assert(restored.frame().gas_alarm && restored.frame().shaking_alarm &&
           restored.frame().tilt_alarm);
    // Warm-up/conditioning prevents a false claim that gas sensing is ready.
    Engine warm(c, cal);
    for (int i = 0; i < 1000; i++) {
        double t = i * .01;
        warm.gas(t, 2);
        warm.update(t, true, false, false);
    }
    assert(!warm.frame().gas_alarm && !warm.frame().gas_ready);
    // Explicit demo permits a voltage-threshold demonstration after warm-up,
    // without falsely claiming that gas conditioning/readiness is complete.
    Config demo("config/demo.conf");
    Engine demonstration(demo, cal);
    for (int i = 0; i < 300; ++i) {
        double t = i * .01;
        demonstration.gas(t, .8);
        demonstration.update(t, true, false, false, false);
    }
    assert(!demonstration.frame().gas_alarm && !demonstration.frame().gas_alarm_enabled);
    for (int i = 300; i < 600; ++i) {
        double t = i * .01;
        demonstration.gas(t, .8);
        demonstration.update(t, true, false, false, true);
    }
    assert(demonstration.frame().gas_alarm && demonstration.frame().gas_alarm_enabled &&
           demonstration.frame().gas_demo_mode && !demonstration.frame().gas_ready);
    demonstration.update(7, false, false, false, true);
    assert(demonstration.frame().gas_alarm && !demonstration.frame().gas_alarm_enabled);
    for (int i = 800; i < 1400; ++i) {
        double t = i * .01;
        demonstration.gas(t, .1);
        demonstration.update(t, true, false, false, true);
    }
    assert(!demonstration.frame().gas_alarm && !demonstration.frame().gas_ready);
    // A demo eligibility argument alone cannot bypass the normal config gate.
    Engine regular(c, cal);
    for (int i = 0; i < 500; ++i) {
        double t = i * .01;
        regular.gas(t, 2);
        regular.update(t, true, false, false, true);
    }
    assert(!regular.frame().gas_alarm && !regular.frame().gas_alarm_enabled);
    // Tilt-only calibration round-trips without fabricating a gas baseline.
    auto cp =
        std::filesystem::temp_directory_path() / ("safeplace-cal-" + std::to_string(getpid()));
    Calibration tilt_only;
    tilt_only.valid = true;
    tilt_only.captured_at = utc(now());
    tilt_only.save(cp);
    auto recovered = Calibration::load(cp);
    assert(recovered.valid && std::isnan(recovered.gas_v));
    Engine tilt_reference_only(c, recovered);
    tilt_reference_only.gas(0, .4);
    assert(std::isnan(tilt_reference_only.frame().gas_response_delta_v));
    cal.captured_at = utc(now());
    cal.save(cp);
    assert(std::abs(Calibration::load(cp).gas_v - .4) < 1e-10);
    std::filesystem::remove(cp);
    // Forecast must be tested out-of-sample against persistence at its own horizon.
    std::vector<std::pair<double, double>> linear, flat, gap;
    for (int i = 0; i < 120; i++) {
        linear.push_back({double(i), .4 + i * .005});
        flat.push_back({double(i), .4});
    }
    auto forecasted = forecast(linear, 30, 0, 3.3);
    assert(forecasted.valid && forecasted.method == "linear_trend");
    assert(std::abs(forecasted.projected - (.4 + 149 * .005)) < 1e-6);
    auto held = forecast(flat, 30, 0, 3.3);
    assert(held.valid && held.method == "persistence");
    gap = linear;
    gap[50].first += 10;
    assert(!forecast(gap, 30, 0, 3.3).valid);
    assert(!forecast(std::vector<std::pair<double, double>>(linear.begin(), linear.begin() + 20),
                     30, 0, 3.3)
                .valid);
    auto short_history = forecast(
        std::vector<std::pair<double, double>>(linear.begin(), linear.begin() + 12), 30, 0, 3.3);
    assert(!short_history.valid && short_history.samples == 12 && short_history.span_s == 11);
    // CSV persistence is round-trippable and missing readings stay missing.
    f.timestamp = now();
    f.seq = 123;
    f.gas_v = NAN;
    f.simulated = true;
    auto parsed = parse_csv(frame_csv(f));
    assert(parsed && parsed->seq == 123 && std::isnan(parsed->gas_v) && parsed->simulated);
    f.gas_demo_mode = f.gas_alarm_enabled = true;
    auto demo_parsed = parse_csv(frame_csv(f));
    assert(demo_parsed && demo_parsed->gas_demo_mode && demo_parsed->gas_alarm_enabled);
    auto legacy_csv = frame_csv(f);
    legacy_csv = legacy_csv.substr(0, legacy_csv.rfind(',', legacy_csv.rfind(',') - 1)) + '\n';
    auto legacy_parsed = parse_csv(legacy_csv);
    assert(legacy_parsed && !legacy_parsed->gas_demo_mode);
    assert(!parse_csv("incomplete,row"));
    auto broken = frame_csv(f);
    auto first = broken.find(',');
    auto second = broken.find(',', first + 1);
    broken.replace(first + 1, second - first - 1, "nan");
    assert(!parse_csv(broken));
    assert(esc("a\"\n\\") == "\"a\\\"\\n\\\\\"");
    std::cout << "PASS: dwell, hysteresis, invalid-data latches, tilt calibration/quality, "
                 "shaking, readiness, explicit demo gating, independent tilt calibration, "
                 "restart restoration, forecasts and backward-compatible serialization\n";
}
