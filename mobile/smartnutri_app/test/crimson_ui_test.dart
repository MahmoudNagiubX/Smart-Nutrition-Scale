import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:smartnutri_app/src/api_client.dart';
import 'package:smartnutri_app/src/api_models.dart';
import 'package:smartnutri_app/src/design_tokens.dart';
import 'package:smartnutri_app/src/smartnutri_app.dart';
import 'package:smartnutri_app/src/sn_artwork.dart';
import 'package:smartnutri_app/src/sn_components.dart';

void main() {
  testWidgets(
    'Crimson Editorial components render and respect reduced motion',
    (tester) async {
      await tester.pumpWidget(
        const MediaQuery(
          data: MediaQueryData(disableAnimations: true),
          child: MaterialApp(
            home: Scaffold(
              body: SingleChildScrollView(
                child: Column(
                  children: [
                    SnWelcomeIllustration(size: 160),
                    SnAuthHeaderArt(size: 52),
                    SnTodayJournalArt(height: 120),
                    SnScanRigArt(height: 120),
                    SnProfileSystemArt(height: 100),
                    SnConnectDiagram(height: 64),
                    SnTabTransition(index: 0, child: Text('Tab body')),
                    SnEditorialBackdrop(
                      variant: SnBackdropVariant.today,
                      child: SizedBox(height: 60, width: 120),
                    ),
                    SnPlateRing(progress: 1.4, hasTarget: true, size: 120),
                    SnPlateRing(progress: 0, hasTarget: false, size: 120),
                    SnScanHalo(
                      active: true,
                      size: 120,
                      child: SnEmptyPlateArt(size: 64),
                    ),
                    SnWeightMetric(valueText: '250', unit: 'g'),
                    SnMacroTile(
                      label: 'PROTEIN',
                      valueText: '45 g',
                      accentColor: SnColors.protein,
                      currentValue: 45,
                      targetValue: 90,
                    ),
                    SnDemoBadge(),
                    SnSaveCheck(size: 28),
                    SnStateBlock(
                      icon: Icons.info_outline_rounded,
                      tone: SnTone.info,
                      title: 'Status',
                      body: 'Authoritative state.',
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pump();
      expect(find.byType(SnWelcomeIllustration), findsOneWidget);
      expect(find.byType(SnAuthHeaderArt), findsOneWidget);
      expect(find.byType(SnTodayJournalArt), findsOneWidget);
      expect(find.byType(SnScanRigArt), findsOneWidget);
      expect(find.byType(SnProfileSystemArt), findsOneWidget);
      expect(find.byType(SnConnectDiagram), findsOneWidget);
      expect(find.byType(SnPlateRing), findsNWidgets(2));
      expect(find.byType(SnScanHalo), findsOneWidget);
      expect(find.byType(SnEmptyPlateArt), findsOneWidget);
      expect(find.text('250 g'), findsOneWidget);
      expect(find.text('45 g'), findsOneWidget);
      expect(find.text('Demo data'), findsOneWidget);
      expect(find.byType(SnSaveCheck), findsOneWidget);
      expect(find.text('Status'), findsOneWidget);
    },
  );

  testWidgets(
    'Welcome renders without overflow at 360x800 and 1.3x text scale',
    (tester) async {
      tester.view.physicalSize = const Size(360, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(
        MediaQuery(
          data: const MediaQueryData(textScaler: TextScaler.linear(1.3)),
          child: SmartNutriApp(key: UniqueKey(), api: _NoopApi()),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('SMART NUTRITION'), findsOneWidget);
      expect(find.text('Your plate, understood.'), findsOneWidget);
      expect(find.byType(SnWelcomeIllustration), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('Local preview Today has no static weekday strip', (
    tester,
  ) async {
    await tester.pumpWidget(MaterialApp(home: SmartNutriShell()));
    await tester.pumpAndSettle();

    expect(find.text('Today').first, findsOneWidget);
    expect(find.text('Mon'), findsNothing);
    expect(find.text('Tue'), findsNothing);
    expect(tester.takeException(), isNull);
  });
}

class _NoopApi extends Fake implements SmartNutriApi {
  @override
  Future<void> configureEndpoint(String rawUrl) async {}

  @override
  Future<ApiUser?> restoreSession() async => null;
}
