import 'package:flutter_test/flutter_test.dart';
import 'package:safeplace/voice_command.dart';

void main() {
  test('Arabic acknowledgment is based on the receipt', () {
    expect(
      shortVoiceAcknowledgment({
        'status': 'queued',
        'reply': 'pretend success',
      }, 'ar'),
      'تم إرسال الطلب.',
    );
    expect(
      shortVoiceAcknowledgment({
        'status': 'queued',
        'user': 'شغل المروحة',
      }, 'auto'),
      'تم إرسال الطلب.',
    );
    expect(
      shortVoiceAcknowledgment({'status': 'not_executed'}, 'en'),
      contains('not completed'),
    );
    expect(
      shortVoiceAcknowledgment({'status': 'awaiting_confirmation'}, 'en'),
      'Please confirm unlocking.',
    );
  });
  test('simulation is never confused with physical movement', () {
    expect(
      shortVoiceAcknowledgment({
        'status': 'state_verified',
        'result': {'mode': 'simulation'},
      }, 'en'),
      'Done in simulation.',
    );
    expect(
      shortVoiceAcknowledgment({
        'status': 'acknowledged',
        'result': {'mode': 'hardware'},
      }, 'en'),
      'Pi acknowledged the request.',
    );
    expect(
      shortVoiceAcknowledgment({
        'status': 'state_verified',
        'result': {'mode': 'hardware'},
      }, 'en'),
      'Check the command result.',
    );
  });
}
