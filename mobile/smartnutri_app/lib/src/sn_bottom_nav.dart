import 'package:flutter/material.dart';

import 'design_tokens.dart';

class SnInsetNavigationBar extends StatelessWidget {
  const SnInsetNavigationBar({
    required this.selectedIndex,
    required this.onDestinationSelected,
    required this.destinations,
    super.key,
  });

  final int selectedIndex;
  final ValueChanged<int> onDestinationSelected;
  final List<NavigationDestination> destinations;

  @override
  Widget build(BuildContext context) => SafeArea(
    top: false,
    child: Padding(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 10),
      child: Container(
        decoration: BoxDecoration(
          color: SnColors.canvas,
          borderRadius: BorderRadius.circular(SnRadius.pill),
          border: Border.all(color: SnColors.border),
        ),
        clipBehavior: Clip.antiAlias,
        child: NavigationBar(
          selectedIndex: selectedIndex,
          onDestinationSelected: onDestinationSelected,
          destinations: destinations,
        ),
      ),
    ),
  );
}
