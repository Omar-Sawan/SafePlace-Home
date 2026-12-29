import 'client.dart';

/// Never use generated conversation as proof that an actuator moved.
String shortVoiceAcknowledgment(Json? response, String language) {
  final arabic =
      language == 'ar' ||
      (language == 'auto' &&
          RegExp(r'[\u0600-\u06ff]').hasMatch('${response?['user'] ?? ''}'));
  String say(String en, String ar) => arabic ? ar : en;
  if (response == null) {
    return say(
      'Not sent. Check the connection.',
      'لم يتم الإرسال. تحقق من الاتصال.',
    );
  }
  final status = response['status'];
  final result = response['result'] is Map
      ? response['result'] as Map
      : <String, dynamic>{};
  if (['failed', 'expired', 'not_executed', 'uncertain'].contains(status) ||
      ['failed', 'expired', 'uncertain'].contains(result['status'])) {
    return say(
      'No. The request was not completed.',
      'لا، لم يكتمل تنفيذ الطلب.',
    );
  }
  if (status == 'awaiting_confirmation' ||
      result['status'] == 'awaiting_confirmation') {
    return say('Please confirm unlocking.', 'أكد فتح القفل أولاً.');
  }
  if (status == 'clarification') {
    return say(
      'Please specify the device or time.',
      'حدد الجهاز أو الوقت من فضلك.',
    );
  }
  if (status == 'out_of_scope') {
    return say('Home requests only.', 'طلبات المنزل فقط.');
  }
  if (status == 'scheduled') {
    return say('Timer saved.', 'تم حفظ المؤقت.');
  }
  if (status == 'cancelled') {
    return say('Timer cancelled.', 'تم إلغاء المؤقت.');
  }
  if (status == 'cancel_requested') {
    return say('Cancellation requested.', 'تم إرسال طلب الإلغاء.');
  }
  if (status == 'saved') {
    return say('Setting saved.', 'تم حفظ الإعداد.');
  }
  if (status == 'state_verified' && result['mode'] == 'simulation') {
    return say('Done in simulation.', 'تم في المحاكاة.');
  }
  if (status == 'acknowledged') {
    return result['mode'] == 'edge_simulation'
        ? say('Demo Pi acknowledged.', 'تم تأكيد الطلب في التجربة.')
        : say(
            'Pi acknowledged the request.',
            'أكد الراسبيري باي استلام الطلب.',
          );
  }
  if (['queued', 'sent', 'pending', 'accepted'].contains(status)) {
    return say('Request sent.', 'تم إرسال الطلب.');
  }
  if (status == 'answered') {
    return say('The result is on screen.', 'النتيجة على الشاشة.');
  }
  return say('Check the command result.', 'راجع نتيجة الطلب.');
}
