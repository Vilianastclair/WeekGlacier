import 'dart:convert';
import 'dart:io';

import 'package:cryptography/cryptography.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:weekglass/app/app_identity.dart';
import 'package:weekglass/features/updates/update_protocol.dart';

void main() {
  final fixture = Directory('test/fixtures/updater');
  test('Python BSDIFF40 patch reconstructs exact Dart bytes', () {
    final base = File('${fixture.path}/base.bin').readAsBytesSync();
    final target = File('${fixture.path}/target.bin').readAsBytesSync();
    final patch = File('${fixture.path}/patch.bin').readAsBytesSync();
    expect(applyBsdiff(base, patch, target.length), target);
  });
  test('zlib output exact and expansion is bounded', () {
    final target = File('${fixture.path}/target.bin').readAsBytesSync();
    final data = File('${fixture.path}/target.zlib').readAsBytesSync();
    expect(decodeUpdateObject(data, 'zlib', target.length), target);
    expect(() => decodeUpdateObject(data, 'zlib', 10), throwsA(anything));
  });
  test('patch rejects malformed header and mismatched output size', () {
    final patch = File('${fixture.path}/patch.bin').readAsBytesSync();
    expect(() => applyBsdiff([], patch, 1), throwsFormatException);
    patch[0] = 0;
    expect(() => applyBsdiff([], patch, 0), throwsFormatException);
  });
  test('Windows unsafe paths rejected', () {
    for (final name in [
      '../evil',
      '/root',
      'a//b',
      'C:evil',
      'CON.txt',
      'a/NUL',
      'a\\b',
      'a.',
      'a ',
      'x:y',
      'a/../b',
    ]) {
      expect(() => safeUpdatePath(name), throwsFormatException, reason: name);
    }
    expect(
      safeUpdatePath('data/flutter_assets/字体.ttf'),
      'data/flutter_assets/字体.ttf',
    );
  });
  test(
    'legacy WeekGlass signed channel is rejected for WeekGlacier isolation',
    () async {
      final legacyData = File('${fixture.path}/channel.json').readAsBytesSync();
      final outer = jsonDecode(utf8.decode(legacyData)) as Map<String, dynamic>;
      final payload = jsonDecode(
        utf8.decode(base64Decode(outer['signed'] as String)),
      ) as Map<String, dynamic>;
      final time = DateTime.parse(payload['generated_at'] as String)
          .add(const Duration(minutes: 1));
      await expectLater(
        verifyUpdateEnvelope(legacyData, channel: true, floor: 16, clock: time),
        throwsFormatException,
      );
    },
  );
  test(
    'signed WeekGlacier channel accepted, tampering and rollback rejected',
    () async {
      final keyPair = await Ed25519().newKeyPair();
      final publicKey = await keyPair.extractPublicKey();
      final publicKeyB64 = base64Encode(publicKey.bytes);
      final generated = DateTime.utc(2026, 11, 29, 0, 0, 0);
      final time = generated.add(const Duration(minutes: 1));
      final manifestHash = sha256(utf8.encode('manifest-body'));
      final payload = <String, dynamic>{
        'schema': 1,
        'kind': AppIdentity.updateChannelKind,
        'product': AppIdentity.updateProduct,
        'platform': 'windows-x64',
        'channel': 'stable',
        'version': '1.0.0',
        'build': 68,
        'generated_at': generated.toIso8601String(),
        'expires_at': generated.add(const Duration(days: 7)).toIso8601String(),
        'manifest': {
          'path': 'manifests/windows-x64/stable/68/$manifestHash.json',
          'sha256': manifestHash,
          'size': 256,
        },
      };
      final raw = utf8.encode(jsonEncode(payload));
      final sig = await Ed25519().sign(raw, keyPair: keyPair);
      final outer = <String, dynamic>{
        'format': 1,
        'key_id': sha256(publicKey.bytes),
        'signed': base64Encode(raw),
        'signature': base64Encode(sig.bytes),
      };
      final data = utf8.encode(jsonEncode(outer));

      expect(
        (await verifyUpdateEnvelope(
          data,
          channel: true,
          floor: 68,
          clock: time,
          publicKeyOverride: publicKeyB64,
        ))['build'],
        68,
      );
      await expectLater(
        verifyUpdateEnvelope(
          data,
          channel: true,
          floor: 69,
          clock: time,
          publicKeyOverride: publicKeyB64,
        ),
        throwsFormatException,
      );
      await expectLater(
        verifyUpdateEnvelope(
          data,
          channel: true,
          floor: 68,
          clock: time.add(const Duration(days: 8)),
          publicKeyOverride: publicKeyB64,
        ),
        throwsFormatException,
      );
      outer['signed'] = base64Encode(
        utf8.encode(jsonEncode({...payload, 'build': 999})),
      );
      await expectLater(
        verifyUpdateEnvelope(
          utf8.encode(jsonEncode(outer)),
          channel: true,
          floor: 68,
          clock: time,
          publicKeyOverride: publicKeyB64,
        ),
        throwsFormatException,
      );
    },
  );
  test('staging verifies hashes and rejects unexpected executable', () async {
    final root = await Directory.systemTemp.createTemp('wg-update-test-');
    try {
      await File('${root.path}/safe.bin').writeAsBytes([1, 2, 3]);
      final manifest = {
        'files': [
          {
            'path': 'safe.bin',
            'size': 3,
            'sha256': sha256([1, 2, 3]),
          },
        ],
      };
      await verifyStagedUpdate(root, manifest);
      await File('${root.path}/unexpected.exe').writeAsBytes([4]);
      await expectLater(
        verifyStagedUpdate(root, manifest),
        throwsFormatException,
      );
    } finally {
      await root.delete(recursive: true);
    }
  });
}
