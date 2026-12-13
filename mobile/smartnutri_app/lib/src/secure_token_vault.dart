import 'package:flutter/services.dart';

import 'api_client.dart';

class AndroidSecureTokenVault implements SecureTokenVault {
  const AndroidSecureTokenVault();

  static const MethodChannel _channel = MethodChannel(
    'org.smartnutri/secure_token_vault',
  );

  @override
  Future<StoredCredential?> read() async {
    final value = await _channel.invokeMapMethod<String, Object?>('read');
    if (value == null) return null;
    final origin = value['origin'];
    final token = value['token'];
    if (origin is! String ||
        token is! String ||
        origin.isEmpty ||
        token.isEmpty) {
      return null;
    }
    return StoredCredential(origin: origin, token: token);
  }

  @override
  Future<void> write(StoredCredential credential) async {
    await _channel.invokeMethod<void>('write', {
      'origin': credential.origin,
      'token': credential.token,
    });
  }

  @override
  Future<void> clear() async {
    await _channel.invokeMethod<void>('clear');
  }

  @override
  Future<bool> readLanDemoHttpEnabled() async {
    final value = await _channel.invokeMethod<bool>('readLanDemoHttpEnabled');
    return value ?? false;
  }

  @override
  Future<void> writeLanDemoHttpEnabled(bool enabled) async {
    await _channel.invokeMethod<void>('writeLanDemoHttpEnabled', {
      'enabled': enabled,
    });
  }
}
