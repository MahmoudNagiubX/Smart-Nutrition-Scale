import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/smartnutri_app.dart';

Future<void> _tapVisible(WidgetTester tester, Key key) async {
  final target = find.byKey(key);
  await tester.scrollUntilVisible(
    target,
    200,
    scrollable: find.byType(Scrollable).first,
    maxScrolls: 12,
  );
  await tester.pumpAndSettle();
  await tester.tap(target);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets(
    'live scan clearly reports that no devices or backend are connected',
    (tester) async {
      await tester.pumpWidget(SmartNutriApp(key: UniqueKey()));
      expect(find.text('LOCAL PREVIEW'), findsOneWidget);
      expect(find.text('The local service is not connected'), findsOneWidget);
      expect(
        find.text(
          'No camera, scale, or account data is shown in this preview.',
        ),
        findsOneWidget,
      );

      await _tapVisible(tester, const ValueKey('scan-tab'));
      expect(find.text('Live session unavailable'), findsOneWidget);
      expect(
        find.text(
          'This app build has no API connection. It has not read from a camera or scale.',
        ),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'manual fixture flow saves an isolated diary entry without inventing nutrition',
    (tester) async {
      await tester.pumpWidget(SmartNutriApp(key: UniqueKey()));
      await _tapVisible(tester, const ValueKey('scan-tab'));
      await _tapVisible(tester, const ValueKey('fixture-preview'));
      expect(
        find.text('DEMO MODE · manual fixture values only'),
        findsOneWidget,
      );

      await _tapVisible(tester, const ValueKey('begin-fixture-flow'));
      await _tapVisible(tester, const ValueKey('fixture-tare'));
      await tester.enterText(
        find.byKey(const ValueKey('fixture-grams')),
        '135',
      );
      await _tapVisible(tester, const ValueKey('add-fixture-event'));
      expect(find.text('135 g'), findsOneWidget);

      await _tapVisible(tester, const ValueKey('review-fixture-meal'));
      expect(
        find.text('Nutrition is not calculated in fixture mode.'),
        findsOneWidget,
      );
      await _tapVisible(tester, const ValueKey('save-fixture-meal'));
      expect(find.text('Fixture meal saved'), findsOneWidget);

      await _tapVisible(tester, const ValueKey('diary-tab'));
      expect(
        find.text('Every item below is fixture data stored in memory only.'),
        findsOneWidget,
      );
      expect(find.text('Fixture meal 1'), findsOneWidget);
      expect(find.text('135 g'), findsOneWidget);
      expect(find.text('Nutrition was not calculated.'), findsOneWidget);
    },
  );

  testWidgets('fixture data can be reset and device states stay explicit', (
    tester,
  ) async {
    await tester.pumpWidget(SmartNutriApp(key: UniqueKey()));
    await _tapVisible(tester, const ValueKey('profile-tab'));
    expect(find.text('Not connected by this app build'), findsOneWidget);
    expect(find.text('No capture source configured'), findsOneWidget);
    expect(find.text('No scale source configured'), findsOneWidget);

    await _tapVisible(tester, const ValueKey('fixture-preview-from-profile'));
    await _tapVisible(tester, const ValueKey('profile-tab'));
    await _tapVisible(tester, const ValueKey('reset-fixture-data'));
    expect(find.text('LOCAL PREVIEW'), findsOneWidget);
    expect(find.text('No meal recorded'), findsOneWidget);
  });
}
