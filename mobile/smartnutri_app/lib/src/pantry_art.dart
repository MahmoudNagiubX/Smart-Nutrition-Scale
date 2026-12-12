part of 'food_illustrations.dart';

// Original 48-unit illustrations. Recipes share silhouettes across related foods.
const _families = <String, String>{
  'apple': 'apple',
  'banana': 'banana',
  'carrot': 'carrot',
  'cucumber': 'cucumber cucumber_pickled_ch zucchini',
  'orange': 'orange',
  'egg': 'egg',
  'chicken': 'chicken chicken_duck',
  'tomato': 'tomato',
  'strawberry': 'strawberries strawberry',
  'bread': 'bread bread_white',
  'pasta': 'pasta pasta_n_s pasta_spaghetti noodles',
  'rice': 'rice',
  'grapes': 'grape',
  'fries': 'french_fries chips_french_fries',
  'chocolate': 'chocolate dark_chocolate',
  'biscuit': 'biscuit',
  'nuts': 'nuts',
  'loaf': 'braided_white_loaf_ch bread_whole_wheat bread_wholemeal',
  'cup': 'cappuccino coffee espresso tea white_coffee',
  'glass': 'water beer glucose_drink_50g juice juice_orange milk milkshake mixed_milk_beverage',
  'wine': 'wine wine_red wine_white',
  'bowl': 'soup hummus yogurt tomato_sauce sauce mayonnaise cream_double_cream_heavy_cream_45',
  'salad': 'salad mixed_salad_chopped_without_sauce mixed_vegetables salad_leaf_salad_green',
  'jar': 'honey jam',
  'round':
      'apricot peach lemon mango potato onion red_radish pumpkin melon fig',
  'pear': 'pear avocado aubergine_eggplant eggplant',
  'fruit': 'kiwi watermelon pineapple',
  'berry': 'blueberry blueberries raspberry raspberries cherry black_olives olives dried_cranberries',
  'pepper': 'pepper bell_pepper_red_raw',
  'leaf': 'leaf_spinach salad_rocket rape cilantro_mint lettuce cabbage kelp seaweed',
  'stems': 'asparagus bamboo_shoots bean_sprouts celery_stick french_beans green_beans okra snow_peas spring_onion pasta_penne',
  'tree': 'broccoli cauliflower',
  'mushroom': 'mushroom white_button_mushroom king_oyster_mushroom enoki_mushroom oyster_mushroom shiitake',
  'cheese':
      'cheese_n_s cheese_butter hard_cheese parmesan gruyere_ch soft_cheese',
  'block': 'butter feta tofu mozzarella',
  'fish': 'fish salmon salmon_smoked',
  'meat': 'steak pork beef_n_s lamb fried_meat ham_raw ham_n_s salami_ch',
  'bacon': 'bacon',
  'sausage': 'sausage',
  'seed': 'almond almonds cashew chickpeas date peanut red_beans soy walnut',
  'cone': 'ice_cream ice_cream_n_s',
  'wedge': 'cake pie pizza pizza_margherita_baked',
  'pastry': 'croissant wonton_dumplings hanamaki_baozi',
  'dessert': 'pudding egg_tart',
  'burger': 'hamburg',
  'mix': 'other_ingredients',
  'candy': 'candy',
  'sea': 'crab shrimp shellfish',
  'root': 'ginger garlic white_radish',
  'corn': 'corn popcorn',
};
final _datasetArt = <String, String>{
  for (final family in _families.entries)
    for (final id in family.value.split(' ')) id: family.key,
};
const _names = {
  'beef_n_s': 'Beef',
  'cheese_n_s': 'Cheese',
  'ham_n_s': 'Ham',
  'ice_cream_n_s': 'Ice cream',
  'pasta_n_s': 'Pasta',
  'mixed_salad_chopped_without_sauce': 'Chopped salad',
  'cream_double_cream_heavy_cream_45': 'Heavy cream',
  'salad_leaf_salad_green': 'Green salad',
  'aubergine_eggplant': 'Eggplant',
  'cucumber_pickled_ch': 'Pickled cucumber',
  'bell_pepper_red_raw': 'Red pepper',
  'braided_white_loaf_ch': 'Braided loaf',
  'gruyere_ch': 'Gruyere',
  'salami_ch': 'Salami',
  'pizza_margherita_baked': 'Margherita pizza',
  'chips_french_fries': 'French fries',
  'juice_orange': 'Orange juice',
  'rape': 'Rapeseed greens',
  'chicken_duck': 'Chicken or duck',
  'cilantro_mint': 'Cilantro or mint',
  'cheese_butter': 'Cheese or butter',
};
FoodIllustrationDefinition? _datasetDefinition(String id) {
  final key = id.replaceFirst(RegExp(r'^myfoodrepo-v2\.1:'), '');
  final family = _datasetArt[key];
  if (family == null) return null;
  return FoodIllustrationDefinition(
    foodId: id,
    illustrationKey: family + '|' + key,
    displayName:
        _names[key] ??
        key[0].toUpperCase() + key.substring(1).replaceAll('_', ' '),
    preparationQualifier: null,
  );
}

void _paintPantry(Canvas c, String family, String id) {
  const red = Color(0xffcb4046),
      green = Color(0xff54844b),
      lime = Color(0xffa6c958),
      gold = Color(0xfff5bb48),
      cream = Color(0xfffff1ce),
      brown = Color(0xff915337),
      pink = Color(0xfff68d77),
      purple = Color(0xff594376),
      blue = Color(0xff98cdd0),
      ink = Color(0xff523331);
  final edge = Paint()
    ..color = ink.withValues(alpha: .52)
    ..style = PaintingStyle.stroke
    ..strokeJoin = StrokeJoin.round
    ..strokeWidth = 1.05;
  void fill(Path p, Color color) {
    c.drawPath(
      p,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            Color.lerp(color, Colors.white, .20)!,
            color,
            Color.lerp(color, ink, .15)!,
          ],
        ).createShader(p.getBounds()),
    );
    c.drawPath(p, edge);
  }

  void oval(double x, double y, double w, double h, Color color) => fill(
    Path()..addOval(Rect.fromCenter(center: Offset(x, y), width: w, height: h)),
    color,
  );
  void box(
    double x,
    double y,
    double w,
    double h,
    Color color, [
    double r = 2,
  ]) => fill(
    Path()..addRRect(
      RRect.fromRectAndRadius(Rect.fromLTWH(x, y, w, h), Radius.circular(r)),
    ),
    color,
  );
  void line(
    double x,
    double y,
    double u,
    double v,
    Color color, [
    double width = 1.6,
  ]) => c.drawLine(
    Offset(x, y),
    Offset(u, v),
    Paint()
      ..strokeCap = StrokeCap.round
      ..strokeWidth = width
      ..color = color,
  );
  void sprig() {
    line(24, 16, 26, 8, brown, 2);
    fill(
      Path()
        ..moveTo(25, 12)
        ..quadraticBezierTo(17, 15, 14, 7)
        ..quadraticBezierTo(24, 5, 25, 12),
      green,
    );
  }

  void turn(double angle, void Function() paint) {
    c.save();
    c.translate(24, 24);
    c.rotate(angle);
    c.translate(-24, -24);
    paint();
    c.restore();
  }

  c.drawOval(
    const Rect.fromLTWH(10, 36, 28, 4),
    Paint()..color = const Color(0x17523331),
  );
  switch (family) {
    case 'cup':
      oval(35, 25, 13, 13, cream);
      oval(35, 25, 8, 8, SnColors.warm);
      oval(22, 36, 31, 5, blue);
      box(9, 17, 26, 18, cream, 7);
      oval(22, 18, 26, 9, cream);
      oval(
        22,
        18,
        21,
        6,
        id == 'tea'
            ? gold
            : id == 'espresso'
            ? ink
            : brown,
      );
      if (id == 'cappuccino' || id == 'white_coffee')
        oval(22, 18, 12, 4, cream);
      line(18, 11, 16, 7, brown);
      line(24, 10, 25, 6, brown);
    case 'glass':
    case 'wine':
      final wine = family == 'wine';
      final liquid = switch (id) {
        'wine_red' || 'wine' => red,
        'wine_white' => cream,
        'water' || 'glucose_drink_50g' => blue,
        'milk' => Colors.white,
        'milkshake' || 'mixed_milk_beverage' => pink,
        _ => gold,
      };
      if (wine) {
        line(24, 27, 24, 39, ink);
        line(17, 39, 31, 39, ink);
      }
      final bottom = wine ? 29.0 : 39.0;
      fill(
        Path()
          ..moveTo(12, 10)
          ..lineTo(36, 10)
          ..quadraticBezierTo(36, bottom, 29, bottom)
          ..lineTo(19, bottom)
          ..quadraticBezierTo(12, bottom, 12, 10),
        const Color(0xffdfeff0),
      );
      box(15, 16, 18, bottom - 18, liquid, 4);
      oval(24, 16, 18, 4, id == 'beer' ? cream : liquid);
      line(18, 19, 19, 24, Colors.white);
      if (id.contains('shake') || id.contains('juice'))
        line(28, 20, 32, 6, red, 2.5);
    case 'bowl':
    case 'salad':
      fill(
        Path()
          ..moveTo(6, 20)
          ..lineTo(42, 20)
          ..quadraticBezierTo(39, 38, 24, 38)
          ..quadraticBezierTo(9, 38, 6, 20),
        blue,
      );
      oval(24, 20, 36, 12, cream);
      oval(
        24,
        20,
        31,
        9,
        id.contains('sauce')
            ? red
            : id == 'soup' || id == 'hummus'
            ? gold
            : cream,
      );
      if (family == 'salad') {
        for (var i = 0; i < 5; i++) {
          oval(12 + i * 6, 18.0 - (i % 2) * 4, 10, 11, i.isEven ? lime : green);
        }
        oval(19, 19, 7, 7, red);
        oval(32, 16, 6, 6, gold);
      } else {
        line(18, 20, 22, 19, green);
        line(26, 21, 30, 19, green);
      }
      line(14, 28, 21, 32, cream);
    case 'jar':
      box(12, 13, 24, 26, id == 'jam' ? red : gold, 6);
      box(11, 9, 26, 7, brown);
      box(12, 21, 24, 12, cream);
      oval(24, 27, 9, 8, id == 'jam' ? red : gold);
    case 'round':
      final color = switch (id) {
        'lemon' || 'mango' => gold,
        'onion' || 'fig' => purple,
        'red_radish' => red,
        'potato' => brown,
        'melon' => lime,
        'pumpkin' => const Color(0xffe87921),
        _ => pink,
      };
      oval(24, 26, 30, id == 'lemon' ? 21 : 27, color);
      if (id == 'potato') {
        for (var i = 0; i < 4; i++) {
          oval(15.0 + 6 * i, 24 + 5 * (i % 2), 2, 2, ink);
        }
      } else {
        sprig();
        line(15, 21, 18, 18, cream, 2.5);
        if (id == 'pumpkin' || id == 'melon') oval(24, 26, 14, 26, color);
      }
    case 'pear':
      fill(
        Path()
          ..moveTo(17, 15)
          ..cubicTo(19, 8, 29, 8, 31, 15)
          ..cubicTo(31, 21, 40, 24, 37, 33)
          ..cubicTo(33, 43, 14, 42, 11, 33)
          ..cubicTo(9, 24, 17, 21, 17, 15),
        id.contains('eggplant')
            ? purple
            : id == 'pear'
            ? lime
            : green,
      );
      if (id == 'avocado') {
        oval(24, 27, 20, 22, lime);
        oval(24, 30, 11, 11, brown);
      } else {
        sprig();
        line(16, 29, 18, 25, cream);
      }
    case 'fruit':
      if (id == 'watermelon') {
        fill(
          Path()
            ..moveTo(6, 17)
            ..lineTo(42, 17)
            ..cubicTo(40, 44, 8, 44, 6, 17),
          green,
        );
        fill(
          Path()
            ..moveTo(9, 17)
            ..lineTo(39, 17)
            ..cubicTo(36, 38, 12, 38, 9, 17),
          red,
        );
        for (var i = 0; i < 3; i++) {
          oval(16.0 + 8 * i, 22 + 3 * (i % 2), 2, 3, ink);
        }
      } else if (id == 'kiwi') {
        oval(24, 24, 31, 31, brown);
        oval(24, 24, 27, 27, lime);
        oval(24, 24, 9, 14, cream);
        for (var i = 0; i < 12; i++) {
          turn(i * math.pi / 6, () => oval(24, 15, 1.4, 2, ink));
        }
      } else {
        for (var i = -1; i <= 1; i++) {
          line(24, 18, 24.0 + 9 * i, 7, green, 5);
        }
        oval(24, 28, 22, 25, gold);
        for (var i = 0; i < 3; i++) {
          line(15, 24.0 + 4 * i, 29, 20.0 + 4 * i, brown);
        }
      }
    case 'berry' when id.startsWith('rasp'):
      for (var i = 0; i < 3; i++) {
        for (var j = 0; j < 4 - i; j++) {
          oval(12.0 + 4 * i + 8 * j, 16.0 + 8 * i, 10, 10, red);
        }
      }
      sprig();
    case 'berry':
      final color = id.startsWith('blue')
          ? purple
          : id.contains('olives')
          ? ink
          : red;
      if (id == 'cherry') {
        line(14, 28, 25, 9, green);
        line(32, 28, 25, 9, green);
        sprig();
      } else {
        oval(24, 17, 16, 16, color);
        oval(24, 16, 5, 4, ink);
      }
      for (final x in [16.0, 32.0]) {
        oval(x, 29, 16, 17, color);
        line(x - 4, 26, x - 2, 24, cream);
      }
    case 'pepper':
      for (var i = 0; i < 3; i++) {
        oval(16.0 + 8 * i, 26, 13, 24, red);
      }
      line(24, 17, 26, 9, green, 4);
    case 'leaf':
      for (var i = -2; i <= 2; i++) {
        turn(i * .48, () {
          oval(24, 21, 14, 26, i.isEven ? green : lime);
          line(24, 15, 24, 37, cream);
        });
      }
    case 'stems' when id == 'pasta_penne':
      turn(.55, () {
        for (var i = 0; i < 3; i++) {
          box(10.0 + 10 * i, 12, 8, 25, gold);
          oval(14.0 + 10 * i, 12, 8, 4, brown);
          line(12.0 + 10 * i, 17, 12.0 + 10 * i, 33, cream);
        }
      });
    case 'stems' when id == 'spring_onion':
      for (var i = -1; i <= 1; i++) {
        turn(i * .28, () {
          line(24, 8, 24, 32, green, 5);
          oval(24, 34, 8, 12, cream);
        });
      }
    case 'stems':
      for (var i = -2; i <= 2; i++) {
        turn(i * .25, () {
          box(
            21,
            9,
            6,
            30,
            id == 'pasta_penne' || id == 'bamboo_shoots' ? gold : green,
            3,
          );
          line(23, 13, 23, 30, cream);
        });
      }
    case 'tree':
      line(24, 22, 24, 37, lime, 7);
      line(24, 32, 13, 22, green, 4);
      line(24, 32, 35, 22, green, 4);
      for (var i = 0; i < 3; i++) {
        oval(
          14.0 + 10 * i,
          21.0 - (i % 2) * 7,
          15,
          16,
          id == 'broccoli' ? green : cream,
        );
      }
    case 'mushroom':
      box(18, 18, 12, 21, cream, 5);
      fill(
        Path()
          ..moveTo(7, 24)
          ..cubicTo(9, 3, 39, 3, 41, 24)
          ..quadraticBezierTo(24, 28, 7, 24),
        id == 'white_button_mushroom' ? cream : brown,
      );
      line(15, 18, 19, 14, cream, 3);
    case 'wedge':
    case 'cheese':
      final pizza = id.startsWith('pizza');
      fill(
        Path()
          ..moveTo(8, 34)
          ..lineTo(31, 9)
          ..quadraticBezierTo(41, 18, 40, 32)
          ..close(),
        family == 'cheese' ? gold : cream,
      );
      line(32, 10, 40, 30, brown, 4);
      line(9, 35, 38, 34, pizza ? red : gold, 3);
      for (var i = 0; i < 3; i++) {
        oval(20.0 + 6 * i, 28 - 8 * (i % 2), 5, 5, pizza ? red : gold);
      }
    case 'block':
      for (var i = 0; i < 2; i++) {
        box(
          8.0 + 12 * i,
          13.0 + 7 * i,
          19,
          16,
          id == 'butter' ? gold : cream,
          3,
        );
        line(
          11.0 + 12 * i,
          17.0 + 7 * i,
          23.0 + 12 * i,
          17.0 + 7 * i,
          Colors.white,
          2,
        );
      }
    case 'fish':
      turn(-.45, () {
        fill(
          Path()
            ..moveTo(29, 24)
            ..lineTo(41, 15)
            ..lineTo(41, 33)
            ..close(),
          pink,
        );
        oval(20, 24, 27, 18, id == 'fish' ? blue : pink);
        oval(13, 22, 3, 3, ink);
        line(22, 18, 18, 29, cream);
        line(28, 19, 24, 29, cream);
      });
    case 'meat':
      turn(-.5, () {
        oval(24, 24, 36, 25, cream);
        oval(24, 24, 31, 21, id.startsWith('ham') ? pink : red);
        oval(33, 24, 6, 8, cream);
        line(13, 24, 20, 19, cream);
        line(18, 28, 25, 23, cream);
      });
    case 'bacon':
      for (var i = 0; i < 3; i++) {
        turn(-.6, () {
          box(8, 12 + i * 9, 32, 7, red);
          line(10, 15.0 + 9 * i, 37, 15.0 + 9 * i, pink, 2);
        });
      }
    case 'sausage':
      for (var i = 0; i < 2; i++) {
        turn(-.5, () {
          box(7, 12.0 + 13 * i, 34, 12, brown, 6);
          for (var j = 0; j < 3; j++) {
            line(15 + j * 7, 15.0 + 13 * i, 18 + j * 7, 21.0 + 13 * i, cream);
          }
        });
      }
    case 'seed':
    case 'mix':
      for (var i = 0; i < 5; i++) {
        turn(i * math.pi * 2 / 5, () {
          oval(
            24,
            14,
            id == 'chickpeas' ? 11 : 9,
            14,
            family == 'mix'
                ? [gold, pink, green, cream, blue][i]
                : id == 'red_beans'
                ? red
                : id == 'soy'
                ? lime
                : id == 'chickpeas'
                ? cream
                : brown,
          );
          line(23, 11, 23, 16, cream);
        });
      }
    case 'cone':
      fill(
        Path()
          ..moveTo(14, 22)
          ..lineTo(34, 22)
          ..lineTo(24, 42)
          ..close(),
        gold,
      );
      line(20, 29, 27, 33, brown);
      oval(24, 18, 24, 22, pink);
      oval(21, 12, 9, 5, cream);
    case 'loaf':
      box(6, 14, 36, 23, brown, 10);
      for (var i = 0; i < 3; i++) {
        if (id == 'braided_white_loaf_ch') {
          oval(14.0 + 10 * i, 23, 13, 21, gold);
        } else {
          line(13.0 + 9 * i, 24, 17.0 + 9 * i, 16, cream, 2.6);
          if (id == 'bread_wholemeal') oval(15.0 + 9 * i, 30, 3, 2, gold);
        }
      }
    case 'pastry':
      if (id == 'croissant') {
        for (var i = -2; i <= 2; i++) {
          turn(i * .56, () => oval(24, 14, 12, 18.0 - i.abs() * 4, gold));
        }
        line(21, 11, 23, 9, cream, 2);
      } else {
        oval(24, 27, 33, 23, cream);
        for (var i = -2; i <= 2; i++) {
          line(24, 14, 24.0 + 6 * i, 23, brown, 1.2);
        }
        if (id == 'hanamaki_baozi') oval(24, 14, 9, 6, cream);
      }
    case 'dessert':
      oval(24, 32, 35, 9, blue);
      box(11, 15, 26, 18, gold, 6);
      oval(24, 16, 24, 9, cream);
      oval(24, 16, 17, 6, id == 'egg_tart' ? gold : brown);
    case 'burger':
      oval(24, 21, 33, 23, gold);
      box(8, 29, 32, 9, gold, 4);
      box(7, 23, 34, 8, brown, 4);
      line(8, 22, 39, 22, green, 3);
      line(15, 16, 17, 15, cream);
      line(25, 14, 27, 15, cream);
    case 'candy':
      turn(-.45, () {
        for (var i = 0; i < 2; i++) {
          fill(
            Path()
              ..moveTo(24, 24)
              ..lineTo(6.0 + 36 * i, 15)
              ..lineTo(6.0 + 36 * i, 33)
              ..close(),
            pink,
          );
        }
        oval(24, 24, 21, 20, red);
        line(19, 20, 27, 31, cream, 3);
      });
    case 'sea':
      if (id == 'shellfish') {
        for (var i = -2; i <= 2; i++) {
          turn(i * .4, () => oval(24, 21, 12, 25, pink));
        }
      } else if (id == 'shrimp') {
        for (var i = 0; i < 6; i++) {
          turn(i * .68, () => oval(24, 14, 13 - i * 1.0, 12, pink));
        }
        oval(20, 13, 3, 3, ink);
      } else {
        for (final x in [9.0, 39.0]) {
          oval(x, 17, 9, 11, red);
          line(x, 21, 24, 28, red, 4);
          line(x, 34, 24, 27, red, 3);
        }
        oval(24, 26, 25, 16, red);
        oval(19, 22, 3, 4, ink);
        oval(29, 22, 3, 4, ink);
      }
    case 'root':
      for (var i = -1; i <= 1; i++) {
        turn(
          i * .55,
          () => oval(24, 27, 14, 22, id == 'ginger' ? gold : cream),
        );
      }
      sprig();
    case 'corn':
      if (id == 'popcorn') {
        box(12, 18, 24, 21, red);
        for (var i = 0; i < 3; i++) {
          line(16.0 + 8 * i, 22, 16.0 + 8 * i, 37, cream, 3);
          oval(15.0 + 9 * i, 17.0 - (i % 2) * 4, 12, 12, cream);
        }
      } else {
        turn(.5, () {
          oval(24, 24, 19, 34, gold);
          for (var i = 0; i < 5; i++) {
            line(17, 14.0 + 5 * i, 31, 14.0 + 5 * i, cream);
          }
          line(15, 26, 23, 39, green, 5);
        });
      }
    default:
      throw StateError('Unknown illustration family ' + family);
  }
}
