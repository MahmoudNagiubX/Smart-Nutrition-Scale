import 'dart:async';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api_client.dart';
import 'api_models.dart';
import 'design_tokens.dart';
import 'food_illustrations.dart';
import 'sn_bottom_nav.dart';
import 'sn_plate_mark.dart';

class ScaleModelPreview extends StatelessWidget {
  const ScaleModelPreview({required this.size, super.key});

  final double size;

  @override
  Widget build(BuildContext context) => SizedBox(
    height: size,
    width: double.infinity,
    child: Center(
      child: Image.asset(
        'assets/scale/scale_model_preview.png',
        width: size,
        height: size,
        fit: BoxFit.contain,
        semanticLabel: '3D preview of the SmartNutri scale assembly',
      ),
    ),
  );
}

class SmartNutriLanding extends StatefulWidget {
  const SmartNutriLanding({
    required this.api,
    required this.buildFixturePreview,
    this.defaultEndpoint = '',
    super.key,
  });

  final SmartNutriApi api;
  final Widget Function(VoidCallback onExit) buildFixturePreview;
  final String defaultEndpoint;

  @override
  State<SmartNutriLanding> createState() => _SmartNutriLandingState();
}

enum _LandingPage { welcome, signIn, createAccount }

class _SmartNutriLandingState extends State<SmartNutriLanding> {
  late final TextEditingController _endpointController;
  final GlobalKey<FormState> _signInFormKey = GlobalKey<FormState>();
  final GlobalKey<FormState> _createAccountFormKey = GlobalKey<FormState>();
  final TextEditingController _displayNameController = TextEditingController();
  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  final TextEditingController _confirmationController = TextEditingController();
  ApiUser? _user;
  _LandingPage _page = _LandingPage.welcome;
  bool _fixturePreview = false;
  bool _busy = false;
  bool _showPassword = false;
  bool _showConfirmation = false;
  String? _message;
  bool _isError = false;

  @override
  void initState() {
    super.initState();
    _endpointController = TextEditingController(text: widget.defaultEndpoint);
    if (widget.defaultEndpoint.isNotEmpty) _restore();
  }

  Future<void> _restore() async {
    try {
      await widget.api.configureEndpoint(widget.defaultEndpoint);
      final user = await widget.api.restoreSession();
      if (mounted && user != null) setState(() => _user = user);
    } on ApiClientException {
      // A configured but offline service remains on the sign-in screen.
    } catch (_) {
      // Secure storage may be unavailable on this device; do not expose plugin details.
    }
  }

  Future<bool> _configure() async {
    try {
      await widget.api.configureEndpoint(_endpointController.text);
      return true;
    } on ApiClientException catch (error) {
      _show(error.message, error: true);
      return false;
    }
  }

  Future<void> _signIn() async {
    if (_busy || !(_signInFormKey.currentState?.validate() ?? false)) return;
    if (!await _configure()) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final user = await widget.api.login(
        _emailController.text.trim(),
        _passwordController.text,
      );
      if (!mounted) return;
      _passwordController.clear();
      setState(() {
        _user = user;
        _isError = false;
        _message = null;
      });
    } on ApiClientException catch (error) {
      _show(error.message, error: true);
    } catch (_) {
      _show(
        'The service connection failed. Check the address and try again.',
        error: true,
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _register() async {
    if (_busy || !(_createAccountFormKey.currentState?.validate() ?? false)) {
      return;
    }
    if (!await _configure()) return;
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final response = await widget.api.register(
        _emailController.text.trim(),
        _passwordController.text,
        displayName: _displayNameController.text.trim(),
      );
      if (!mounted) return;
      _passwordController.clear();
      _confirmationController.clear();
      _show(response.message);
      if (mounted) setState(() => _page = _LandingPage.signIn);
    } on ApiClientException catch (error) {
      _show(error.message, error: true);
    } catch (_) {
      _show(
        'The service connection failed. Check the address and try again.',
        error: true,
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _show(String message, {bool error = false}) {
    if (!mounted) return;
    setState(() {
      _message = message;
      _isError = error;
    });
  }

  Future<void> _openConnectionSettings() async {
    var testing = false;
    String? status;
    var failed = false;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          title: const Text('Connect to your local service'),
          content: SizedBox(
            width: 420,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TextField(
                  key: const ValueKey('service-endpoint'),
                  controller: _endpointController,
                  keyboardType: TextInputType.url,
                  autocorrect: false,
                  decoration: const InputDecoration(
                    labelText: 'Service URL',
                    hintText: 'https://your-local-service:8000',
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  'Use HTTPS outside an explicitly enabled loopback debug test.',
                  style: Theme.of(dialogContext).textTheme.bodySmall,
                ),
                if (status != null) ...[
                  const SizedBox(height: 12),
                  _InlineMessage(message: status!, isError: failed),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: testing
                  ? null
                  : () => Navigator.of(dialogContext).pop(),
              child: const Text('Close'),
            ),
            FilledButton.icon(
              key: const ValueKey('test-service-connection'),
              onPressed: testing
                  ? null
                  : () async {
                      setDialogState(() {
                        testing = true;
                        status = null;
                      });
                      try {
                        await widget.api.configureEndpoint(
                          _endpointController.text,
                        );
                        final health = await widget.api.health();
                        final mode = health.mode == 'fixture'
                            ? 'isolated fixture service'
                            : 'local service';
                        setDialogState(() {
                          status =
                              'Connected to the $mode. API: ${health.api}; camera: ${health.camera}; scale: ${health.scale}; detector: ${health.detector}.';
                          failed = false;
                        });
                      } on ApiClientException catch (error) {
                        setDialogState(() {
                          status = error.message;
                          failed = true;
                        });
                      } catch (_) {
                        setDialogState(() {
                          status = 'The service did not respond. Check the address and try again.';
                          failed = true;
                        });
                      } finally {
                        setDialogState(() => testing = false);
                      }
                    },
              icon: testing
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.link_rounded),
              label: Text(testing ? 'Testing…' : 'Test connection'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _logout() async {
    var failed = false;
    try {
      await widget.api.logout();
    } catch (_) {
      failed = true;
    }
    if (!mounted) return;
    setState(() {
      _user = null;
      _page = _LandingPage.welcome;
      _message = failed
          ? 'This device signed out. The service could not confirm token revocation while offline.'
          : 'Signed out of the local service.';
      _isError = failed;
    });
  }

  @override
  void dispose() {
    _endpointController.dispose();
    _displayNameController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    _confirmationController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_fixturePreview) {
      return widget.buildFixturePreview(
        () => setState(() => _fixturePreview = false),
      );
    }
    final user = _user;
    if (user != null) {
      return ConnectedSmartNutriShell(
        api: widget.api,
        user: user,
        onLogout: _logout,
      );
    }
    return switch (_page) {
      _LandingPage.welcome => _buildWelcome(),
      _LandingPage.signIn => _buildSignIn(),
      _LandingPage.createAccount => _buildCreateAccount(),
    };
  }

  Widget _buildWelcome() => Scaffold(
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(24, 36, 24, 32),
            children: [
              const _BrandMark(),
              const SizedBox(height: 30),
              Text(
                'Your plate, understood.',
                style: Theme.of(context).textTheme.displaySmall,
              ),
              const SizedBox(height: 12),
              Text(
                'Track food with measured additions and nutrition estimates from your local SmartNutri service.',
                style: Theme.of(context).textTheme.bodyLarge,
              ),
              const SizedBox(height: 24),
              _Panel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const ScaleModelPreview(size: 260),
                    const SizedBox(height: 8),
                    Text(
                      'Measured mass. Estimated nutrition.',
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      'Your local service keeps account and meal data on your laptop.',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              FilledButton(
                key: const ValueKey('welcome-get-started'),
                onPressed: () => setState(() {
                  _page = _LandingPage.createAccount;
                  _message = null;
                }),
                child: const Text('Get started'),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                key: const ValueKey('welcome-sign-in'),
                onPressed: () => setState(() {
                  _page = _LandingPage.signIn;
                  _message = null;
                }),
                child: const Text('Sign in'),
              ),
              TextButton.icon(
                key: const ValueKey('welcome-connection-settings'),
                onPressed: _openConnectionSettings,
                icon: const Icon(Icons.settings_ethernet_rounded),
                label: const Text('Connection settings'),
              ),
              if (_message != null) ...[
                const SizedBox(height: 10),
                _InlineMessage(message: _message!, isError: _isError),
              ],
              const SizedBox(height: 14),
              OutlinedButton.icon(
                key: const ValueKey('open-fixture-preview'),
                onPressed: _busy
                    ? null
                    : () => setState(() => _fixturePreview = true),
                icon: const Icon(Icons.science_outlined),
                label: const Text('Open isolated fixture preview'),
              ),
            ],
          ),
        ),
      ),
    ),
  );

  Widget _buildSignIn() => _accountPage(
    title: 'Welcome back.',
    description: 'Sign in to the account stored by your local service.',
    children: [
      Form(
        key: _signInFormKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextFormField(
              key: const ValueKey('account-email'),
              controller: _emailController,
              keyboardType: TextInputType.emailAddress,
              textInputAction: TextInputAction.next,
              autocorrect: false,
              decoration: const InputDecoration(labelText: 'Email'),
              validator: _emailError,
            ),
            const SizedBox(height: 12),
            TextFormField(
              key: const ValueKey('account-password'),
              controller: _passwordController,
              obscureText: !_showPassword,
              textInputAction: TextInputAction.done,
              decoration: InputDecoration(
                labelText: 'Password',
                suffixIcon: IconButton(
                  key: const ValueKey('toggle-password-visibility'),
                  tooltip: _showPassword ? 'Hide password' : 'Show password',
                  onPressed: () =>
                      setState(() => _showPassword = !_showPassword),
                  icon: Icon(
                    _showPassword ? Icons.visibility_off : Icons.visibility,
                  ),
                ),
              ),
              validator: (value) => value == null || value.isEmpty
                  ? 'Enter your password.'
                  : null,
              onFieldSubmitted: (_) => _signIn(),
            ),
            const SizedBox(height: 16),
            FilledButton(
              key: const ValueKey('sign-in'),
              onPressed: _busy ? null : _signIn,
              child: Text(_busy ? 'Connecting…' : 'Sign in'),
            ),
          ],
        ),
      ),
      TextButton(
        key: const ValueKey('connection-settings'),
        onPressed: _openConnectionSettings,
        child: const Text('Connection settings'),
      ),
      TextButton(
        key: const ValueKey('create-account'),
        onPressed: () => setState(() {
          _page = _LandingPage.createAccount;
          _message = null;
        }),
        child: const Text('New to SmartNutri? Create account'),
      ),
    ],
  );

  Widget _buildCreateAccount() => _accountPage(
    title: 'Create your account',
    description: 'Your account and meal history stay on your local service.',
    children: [
      Form(
        key: _createAccountFormKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextFormField(
              key: const ValueKey('account-display-name'),
              controller: _displayNameController,
              textCapitalization: TextCapitalization.words,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(labelText: 'Display name'),
              validator: (value) {
                final name = value?.trim() ?? '';
                if (name.isEmpty || name.length > 60) {
                  return 'Enter a name using 1 to 60 characters.';
                }
                return null;
              },
            ),
            const SizedBox(height: 10),
            TextFormField(
              key: const ValueKey('account-email'),
              controller: _emailController,
              keyboardType: TextInputType.emailAddress,
              textInputAction: TextInputAction.next,
              autocorrect: false,
              decoration: const InputDecoration(labelText: 'Email'),
              validator: _emailError,
            ),
            const SizedBox(height: 10),
            TextFormField(
              key: const ValueKey('account-password'),
              controller: _passwordController,
              obscureText: !_showPassword,
              textInputAction: TextInputAction.next,
              decoration: InputDecoration(
                labelText: 'Password',
                helperText: 'Use at least 12 characters.',
                suffixIcon: IconButton(
                  key: const ValueKey('toggle-password-visibility'),
                  tooltip: _showPassword ? 'Hide password' : 'Show password',
                  onPressed: () =>
                      setState(() => _showPassword = !_showPassword),
                  icon: Icon(
                    _showPassword ? Icons.visibility_off : Icons.visibility,
                  ),
                ),
              ),
              validator: (value) => value == null || value.length < 12
                  ? 'Use at least 12 characters.'
                  : null,
            ),
            const SizedBox(height: 10),
            TextFormField(
              key: const ValueKey('account-password-confirm'),
              controller: _confirmationController,
              obscureText: !_showConfirmation,
              textInputAction: TextInputAction.done,
              decoration: InputDecoration(
                labelText: 'Confirm password',
                suffixIcon: IconButton(
                  key: const ValueKey('toggle-confirm-password-visibility'),
                  tooltip: _showConfirmation
                      ? 'Hide confirmation'
                      : 'Show confirmation',
                  onPressed: () =>
                      setState(() => _showConfirmation = !_showConfirmation),
                  icon: Icon(
                    _showConfirmation ? Icons.visibility_off : Icons.visibility,
                  ),
                ),
              ),
              validator: (value) => value != _passwordController.text
                  ? 'Passwords do not match.'
                  : null,
              onFieldSubmitted: (_) => _register(),
            ),
            const SizedBox(height: 16),
            FilledButton(
              key: const ValueKey('create-account-submit'),
              onPressed: _busy ? null : _register,
              child: Text(_busy ? 'Creating account…' : 'Create account'),
            ),
          ],
        ),
      ),
      TextButton(
        key: const ValueKey('connection-settings'),
        onPressed: _openConnectionSettings,
        child: const Text('Connection settings'),
      ),
      TextButton(
        key: const ValueKey('create-account-sign-in'),
        onPressed: () => setState(() {
          _page = _LandingPage.signIn;
          _message = null;
        }),
        child: const Text('Already have an account? Sign in'),
      ),
    ],
  );

  Widget _accountPage({
    required String title,
    required String description,
    required List<Widget> children,
  }) => Scaffold(
    body: SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(24, 24, 24, 32),
            children: [
              TextButton.icon(
                key: const ValueKey('back-to-welcome'),
                onPressed: () => setState(() {
                  _page = _LandingPage.welcome;
                  _message = null;
                }),
                icon: const Icon(Icons.arrow_back_rounded),
                label: const Text('Back'),
                style: TextButton.styleFrom(alignment: Alignment.centerLeft),
              ),
              const SizedBox(height: 8),
              const _BrandMark(),
              const SizedBox(height: 22),
              Text(title, style: Theme.of(context).textTheme.headlineSmall),
              const SizedBox(height: 8),
              Text(description, style: Theme.of(context).textTheme.bodyMedium),
              const SizedBox(height: 18),
              _Panel(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: children,
                ),
              ),
              if (_message != null) ...[
                const SizedBox(height: 12),
                _InlineMessage(message: _message!, isError: _isError),
              ],
            ],
          ),
        ),
      ),
    ),
  );

  String? _emailError(String? value) {
    final email = value?.trim() ?? '';
    if (!RegExp(r'^[^\s@]+@[^\s@]+$').hasMatch(email)) {
      return 'Enter a valid email address.';
    }
    return null;
  }
}

class ConnectedSmartNutriShell extends StatefulWidget {
  const ConnectedSmartNutriShell({
    required this.api,
    required this.user,
    required this.onLogout,
    super.key,
  });

  final SmartNutriApi api;
  final ApiUser user;
  final Future<void> Function() onLogout;

  @override
  State<ConnectedSmartNutriShell> createState() =>
      _ConnectedSmartNutriShellState();
}

class _ConnectedSmartNutriShellState extends State<ConnectedSmartNutriShell> {
  int _selectedTab = 0;
  final Set<int> _visitedTabs = {0};
  int _reloadKey = 0;

  void _refresh() => setState(() => _reloadKey++);

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      ConnectedTodayScreen(
        api: widget.api,
        reloadKey: _reloadKey,
        onOpenScan: () => _selectTab(1),
        onOpenTrends: _openTrends,
      ),
      ConnectedScanScreen(api: widget.api, onSaved: _refresh),
      ConnectedDiaryScreen(
        api: widget.api,
        reloadKey: _reloadKey,
        onChanged: _refresh,
      ),
      ConnectedProfileScreen(
        api: widget.api,
        user: widget.user,
        reloadKey: _reloadKey,
        onLogout: widget.onLogout,
        onUpdated: _refresh,
      ),
    ];
    final retainedPages = List<Widget>.generate(
      pages.length,
      (index) =>
          _visitedTabs.contains(index) ? pages[index] : const SizedBox.shrink(),
      growable: false,
    );
    return Scaffold(
      body: SafeArea(
        child: IndexedStack(index: _selectedTab, children: retainedPages),
      ),
      bottomNavigationBar: SnInsetNavigationBar(
        selectedIndex: _selectedTab,
        onDestinationSelected: _selectTab,
        destinations: const [
          NavigationDestination(
            key: ValueKey('connected-today-tab'),
            icon: Icon(Icons.today_outlined),
            selectedIcon: Icon(Icons.today),
            label: 'Today',
          ),
          NavigationDestination(
            key: ValueKey('connected-scan-tab'),
            icon: Icon(Icons.center_focus_weak_rounded),
            selectedIcon: Icon(Icons.center_focus_strong_rounded),
            label: 'Scan',
          ),
          NavigationDestination(
            key: ValueKey('connected-diary-tab'),
            icon: Icon(Icons.menu_book_outlined),
            selectedIcon: Icon(Icons.menu_book_rounded),
            label: 'Diary',
          ),
          NavigationDestination(
            key: ValueKey('connected-profile-tab'),
            icon: Icon(Icons.person_outline_rounded),
            selectedIcon: Icon(Icons.person_rounded),
            label: 'Profile',
          ),
        ],
      ),
    );
  }

  void _selectTab(int index) {
    if (index < 0 || index > 3) return;
    setState(() {
      _selectedTab = index;
      _visitedTabs.add(index);
    });
  }

  void _openTrends() {
    Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (_) => ConnectedTrendsScreen(api: widget.api),
      ),
    );
  }
}

class ConnectedTodayScreen extends StatelessWidget {
  const ConnectedTodayScreen({
    required this.api,
    required this.reloadKey,
    required this.onOpenScan,
    required this.onOpenTrends,
    super.key,
  });

  final SmartNutriApi api;
  final int reloadKey;
  final VoidCallback onOpenScan;
  final VoidCallback onOpenTrends;

  @override
  Widget build(BuildContext context) {
    return ListView(
      key: ValueKey('connected-today-$reloadKey'),
      padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
      children: [
        const _PageTitle(
          eyebrow: 'TODAY · LIVE ACCOUNT',
          title: 'A clear picture.',
          description: 'Totals come from saved meals on your local service.',
        ),
        const SizedBox(height: 18),
        _ReloadFutureBuilder<(DailySummary, GoalSettings)>(
          load: () async => (await api.dailySummary(), await api.goals()),
          reloadKey: reloadKey,
          builder: (context, snapshot, retry) {
            if (snapshot.hasError) return _LoadError(onRetry: retry);
            if (!snapshot.hasData)
              return const _LoadingPanel(label: 'Loading today’s saved meals…');
            final (daily, goals) = snapshot.data!;
            final energy = daily.energyKcal;
            final target = goals.energyKcal;
            final nutritionReady =
                daily.mealCount > 0 && daily.nutritionComplete;
            final canShowProgress =
                nutritionReady &&
                energy != null &&
                target != null &&
                target > 0;
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _Panel(
                  child: Row(
                    children: [
                      SizedBox.square(
                        dimension: 106,
                        child: Stack(
                          alignment: Alignment.center,
                          children: [
                            CircularProgressIndicator(
                              value: canShowProgress
                                  ? (energy / target).clamp(0, 1).toDouble()
                                  : 0,
                              strokeWidth: 9,
                              backgroundColor: SnColors.subtle,
                              color: canShowProgress
                                  ? SnColors.primary
                                  : SnColors.border,
                            ),
                            if (canShowProgress)
                              Text('${(energy / target * 100).round()}%')
                            else
                              const SnPlateMark(
                                size: 34,
                                color: SnColors.muted,
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(width: 18),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const _DataLabel(label: 'ENERGY CONSUMED'),
                            const SizedBox(height: 7),
                            Text(
                              nutritionReady && energy != null
                                  ? '${_displayNumber(energy)} kcal'
                                  : '—',
                              style: Theme.of(context).textTheme.headlineSmall,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              target == null
                                  ? 'No personal energy goal set'
                                  : 'Daily target: ${_displayNumber(target)} kcal',
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              daily.mealCount == 0
                                  ? 'No saved meals today'
                                  : !daily.nutritionComplete
                                  ? 'A complete energy total is unavailable.'
                                  : energy == null
                                  ? 'Energy is unavailable for today.'
                                  : target == null || target <= 0
                                  ? 'Set a positive target to see progress.'
                                  : _energyRemaining(energy, target),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: _MetricCard(
                        label: 'SAVED MEALS',
                        value: '${daily.mealCount}',
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _MetricCard(
                        label: 'MEASURED MASS',
                        value: daily.mealCount == 0
                            ? '—'
                            : '${_displayNumber(daily.netMassG)} g',
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                if (nutritionReady)
                  _MacroSummary(daily: daily)
                else
                  _InlineMessage(
                    message: daily.mealCount == 0
                        ? 'Your daily summary will appear after a meal is saved.'
                        : 'Some nutrition values are unknown. Complete totals remain hidden.',
                    isError: false,
                  ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  key: const ValueKey('connected-today-open-scan'),
                  onPressed: onOpenScan,
                  icon: const Icon(Icons.center_focus_strong_rounded),
                  label: const Text('Open Scan'),
                ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    key: const ValueKey('connected-today-open-trends'),
                    onPressed: onOpenTrends,
                    icon: const Icon(Icons.insights_outlined),
                    label: const Text('This week'),
                  ),
                ),
                const SizedBox(height: 12),
                _DeviceStatusCard(api: api),
              ],
            );
          },
        ),
      ],
    );
  }
}

String _energyRemaining(double energy, double target) {
  final difference = target - energy;
  if (difference >= 0) {
    return '${_displayNumber(difference)} kcal to personal target';
  }
  return '${_displayNumber(difference.abs())} kcal above personal target';
}

class _MacroSummary extends StatelessWidget {
  const _MacroSummary({required this.daily});

  final DailySummary daily;

  @override
  Widget build(BuildContext context) {
    String value(String key) {
      final amount = daily.nutrientTotals[key];
      return amount == null ? '—' : '${_displayNumber(amount)} g';
    }

    return Row(
      children: [
        Expanded(
          child: _MetricCard(label: 'PROTEIN', value: value('protein_g')),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _MetricCard(label: 'CARBS', value: value('carbohydrate_g')),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: _MetricCard(label: 'FAT', value: value('fat_g')),
        ),
      ],
    );
  }
}

class _DeviceStatusCard extends StatelessWidget {
  const _DeviceStatusCard({required this.api});

  final SmartNutriApi api;

  @override
  Widget build(BuildContext context) => _ReloadFutureBuilder<ServiceHealth>(
    load: api.health,
    builder: (context, snapshot, retry) {
      if (snapshot.hasError) return _LoadError(onRetry: retry);
      if (!snapshot.hasData)
        return const _LoadingPanel(label: 'Checking device readiness…');
      final health = snapshot.data!;
      return _Panel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const _DataLabel(label: 'SYSTEM READINESS'),
            const SizedBox(height: 8),
            _StateLine(label: 'Backend', state: health.api),
            _StateLine(label: 'Camera', state: health.camera),
            _StateLine(label: 'Scale', state: health.scale),
            _StateLine(label: 'Food model', state: health.detector),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                key: const ValueKey('connected-today-refresh-health'),
                onPressed: retry,
                icon: const Icon(Icons.refresh_rounded),
                label: const Text('Check again'),
              ),
            ),
          ],
        ),
      );
    },
  );
}

class ConnectedTrendsScreen extends StatefulWidget {
  const ConnectedTrendsScreen({required this.api, super.key});

  final SmartNutriApi api;

  @override
  State<ConnectedTrendsScreen> createState() => _ConnectedTrendsScreenState();
}

class _ConnectedTrendsScreenState extends State<ConnectedTrendsScreen> {
  static const _choices = ['Energy', 'Protein', 'Carbs', 'Fat'];
  late Future<(List<DailySummary>, GoalSettings)> _week;
  String _selectedMetric = 'Energy';

  @override
  void initState() {
    super.initState();
    _week = _loadWeek();
  }

  Future<(List<DailySummary>, GoalSettings)> _loadWeek() async {
    final goals = await widget.api.goals();
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final days = List.generate(
      7,
      (index) => today.subtract(Duration(days: 6 - index)),
    );
    final summaries = await Future.wait(
      days.map(
        (day) => widget.api.dailySummary(
          localDay: day,
          timezone: goals.timezoneName,
        ),
      ),
    );
    return (summaries, goals);
  }

  String get _nutrientKey => switch (_selectedMetric) {
    'Protein' => 'protein_g',
    'Carbs' => 'carbohydrate_g',
    'Fat' => 'fat_g',
    _ => 'energy_kcal',
  };

  String get _unit => _selectedMetric == 'Energy' ? 'kcal' : 'g';

  double? _target(GoalSettings goals) => switch (_selectedMetric) {
    'Protein' => goals.proteinG,
    'Carbs' => goals.carbohydrateG,
    'Fat' => goals.fatG,
    _ => goals.energyKcal,
  };

  double? _completeValue(DailySummary day) {
    if (day.mealCount == 0 || !day.nutritionComplete) return null;
    return day.nutrientTotals[_nutrientKey];
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('This week')),
    body: FutureBuilder<(List<DailySummary>, GoalSettings)>(
      future: _week,
      builder: (context, snapshot) {
        if (snapshot.hasError) return _LoadError(onRetry: _reload);
        if (!snapshot.hasData)
          return const _LoadingPanel(label: 'Loading saved days…');
        final (days, goals) = snapshot.data!;
        final target = _target(goals);
        final values = days.map(_completeValue).toList(growable: false);
        final observed = values.whereType<double>().toList(growable: false);
        final maximum =
            <double>[
              if (target != null && target > 0) target,
              ...observed,
            ].fold<double>(
              0,
              (largest, value) => value > largest ? value : largest,
            );
        final scaleMaximum = maximum > 0 ? maximum : 1.0;

        return ListView(
          padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
          children: [
            const _PageTitle(
              eyebrow: 'SAVED MEALS ONLY',
              title: 'Your week.',
              description: 'Each day is requested in your account timezone.',
            ),
            const SizedBox(height: 18),
            Wrap(
              spacing: 8,
              children: _choices
                  .map(
                    (choice) => ChoiceChip(
                      key: ValueKey('trend-metric-$choice'),
                      label: Text(choice),
                      selected: _selectedMetric == choice,
                      onSelected: (_) =>
                          setState(() => _selectedMetric = choice),
                    ),
                  )
                  .toList(growable: false),
            ),
            const SizedBox(height: 14),
            _Panel(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    target == null || target <= 0
                        ? 'No daily ${_selectedMetric.toLowerCase()} target set'
                        : 'Daily target: ${_displayNumber(target)} $_unit',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'A bar appears only for days with saved meals and a complete nutrient total.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: 16),
                  SizedBox(
                    height: 176,
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: List.generate(days.length, (index) {
                        final day = days[index];
                        final value = values[index];
                        final ratio = value == null
                            ? 0.0
                            : (value / scaleMaximum).clamp(0, 1).toDouble();
                        return Expanded(
                          child: Padding(
                            padding: const EdgeInsets.symmetric(horizontal: 3),
                            child: Column(
                              children: [
                                SizedBox(
                                  height: 28,
                                  child: FittedBox(
                                    fit: BoxFit.scaleDown,
                                    child: Text(
                                      day.mealCount == 0
                                          ? '—'
                                          : value == null
                                          ? 'Incomplete'
                                          : _displayNumber(value),
                                      style: Theme.of(context)
                                          .textTheme
                                          .bodySmall,
                                    ),
                                  ),
                                ),
                                Expanded(
                                  child: Align(
                                    alignment: Alignment.bottomCenter,
                                    child: FractionallySizedBox(
                                      heightFactor: ratio,
                                      widthFactor: 0.68,
                                      alignment: Alignment.bottomCenter,
                                      child: DecoratedBox(
                                        decoration: BoxDecoration(
                                          color: SnColors.primary,
                                          borderRadius: BorderRadius.circular(
                                            10,
                                          ),
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                                const SizedBox(height: 8),
                                Text(
                                  _weekday(day.localDay),
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              ],
                            ),
                          ),
                        );
                      }),
                    ),
                  ),
                  if (days.every((day) => day.mealCount == 0)) ...[
                    const SizedBox(height: 8),
                    const _InformationPanel(
                      icon: Icons.insights_outlined,
                      title: 'No saved meals this week',
                      body: 'Daily totals appear here after meals are saved.',
                    ),
                  ],
                ],
              ),
            ),
          ],
        );
      },
    ),
  );

  void _reload() => setState(() => _week = _loadWeek());
}

String _weekday(String day) {
  final date = DateTime.tryParse(day);
  if (date == null) return '—';
  return const ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][date.weekday -
      1];
}

class ConnectedScanScreen extends StatefulWidget {
  const ConnectedScanScreen({
    required this.api,
    required this.onSaved,
    super.key,
  });

  final SmartNutriApi api;
  final VoidCallback onSaved;

  @override
  State<ConnectedScanScreen> createState() => _ConnectedScanScreenState();
}

class _ConnectedScanScreenState extends State<ConnectedScanScreen> {
  late Future<ServiceHealth> _healthFuture;
  bool _saving = false;
  bool _fixtureBusy = false;
  String? _fixtureActionError;
  String? _resolvingEventId;
  bool _liveConnected = false;
  String? _liveError;
  String? _watchingSessionId;
  int _lastRevision = -1;
  String? _savedSessionId;
  MealSessionSnapshot? _liveSession;
  final Map<String, MealEvent> _liveEvents = {};
  final Map<String, _PendingEventResolution> _pendingResolutions = {};
  int _sessionReloadGeneration = 0;
  int _eventReloadGeneration = 0;
  StreamSubscription<SessionUpdate>? _sessionSubscription;
  String? _pendingSaveSessionId;
  MealSaveCommand? _pendingSaveCommand;
  SessionStartCommand? _pendingFixtureStart;
  final Map<String, TareCommand> _pendingFixtureTares = {};
  final Map<String, MealObservationCommand> _pendingFixtureObservations = {};

  @override
  void initState() {
    super.initState();
    _healthFuture = widget.api.health();
  }

  @override
  void didUpdateWidget(covariant ConnectedScanScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.api != widget.api) {
      _healthFuture = widget.api.health();
      unawaited(_sessionSubscription?.cancel());
      _sessionSubscription = null;
      _watchingSessionId = null;
      _liveSession = null;
      _liveEvents.clear();
      _pendingResolutions.clear();
      _savedSessionId = null;
      _pendingSaveSessionId = null;
      _pendingSaveCommand = null;
      _pendingFixtureStart = null;
      _pendingFixtureTares.clear();
      _pendingFixtureObservations.clear();
      _fixtureActionError = null;
    }
  }

  @override
  void dispose() {
    unawaited(_sessionSubscription?.cancel());
    super.dispose();
  }

  Future<void> _startFixtureSession() async {
    if (_fixtureBusy) return;
    setState(() {
      _fixtureBusy = true;
      _fixtureActionError = null;
    });
    try {
      if ((await widget.api.health()).mode != 'fixture') {
        throw const FormatException('Fixture actions require the fixture API.');
      }
      final catalog = await widget.api.catalog(limit: 100);
      if (catalog.isEmpty ||
          catalog.map((item) => item.version).toSet().length != 1) {
        throw const FormatException(
          'The fixture catalog is empty or has mixed versions.',
        );
      }
      await widget.api.registerDevice('fixture-scale');
      final suffix =
          '${DateTime.now().microsecondsSinceEpoch}-${Random.secure().nextInt(1 << 20)}';
      final command = _pendingFixtureStart ??= SessionStartCommand(
        deviceId: 'fixture-scale',
        sessionId: 'fixture-session-$suffix',
        taxonomyVersion: catalog.first.version,
        idempotencyKey: 'fixture-start-$suffix',
        startedAt: DateTime.now().toUtc(),
      );
      final started = await widget.api.startSession(command);
      if (started.sessionId != command.sessionId) {
        throw const FormatException(
          'The service returned a different fixture session.',
        );
      }
      _pendingFixtureStart = null;
      _watchSession(started.sessionId, started.revision);
      if (mounted) {
        setState(() {
          _liveSession = started;
          _sessionReloadGeneration++;
          _eventReloadGeneration++;
        });
      }
    } catch (error) {
      await _refreshFixtureSession();
      _reportFixtureFailure(error);
    } finally {
      if (mounted) setState(() => _fixtureBusy = false);
    }
  }

  Future<void> _tareFixtureSession(MealSessionSnapshot session) async {
    if (_fixtureBusy || session.status != 'awaiting_tare') return;
    setState(() {
      _fixtureBusy = true;
      _fixtureActionError = null;
    });
    try {
      final sequence = session.latestWeightSequence + 1;
      final command = _pendingFixtureTares.putIfAbsent(session.sessionId, () {
        final suffix =
            '${session.sessionId}-${DateTime.now().microsecondsSinceEpoch}';
        return TareCommand(
          eventId: 'fixture-tare-$suffix',
          idempotencyKey: 'fixture-tare-key-$suffix',
          expectedRevision: session.revision,
          weight: _fixtureWeight(
            sequence,
            0,
            DateTime.now().toUtc().add(Duration(milliseconds: sequence * 100)),
          ),
          emptyPlateVerified: true,
          tareAcknowledged: true,
        );
      });
      final updated = await widget.api.acknowledgeTare(
        session.sessionId,
        command,
      );
      if (updated.sessionId != session.sessionId) {
        throw const FormatException(
          'The service returned a different fixture session.',
        );
      }
      _pendingFixtureTares.remove(session.sessionId);
      _adoptFixtureSnapshot(updated);
    } catch (error) {
      await _refreshFixtureSession();
      _reportFixtureFailure(error);
    } finally {
      if (mounted) setState(() => _fixtureBusy = false);
    }
  }

  Future<void> _addFixtureFood(
    MealSessionSnapshot session,
    String foodId,
    double addedMassG,
  ) async {
    if (_fixtureBusy ||
        !session.tareAcknowledged ||
        session.status != 'ready') {
      return;
    }
    setState(() {
      _fixtureBusy = true;
      _fixtureActionError = null;
    });
    try {
      final actionKey = '${session.sessionId}|$foodId|$addedMassG';
      final command = _pendingFixtureObservations.putIfAbsent(actionKey, () {
        final firstWeightSequence = session.latestWeightSequence + 1;
        final newTotalG = session.netMassG + addedMassG;
        final now = DateTime.now().toUtc().add(
          Duration(milliseconds: session.latestWeightSequence * 100),
        );
        final frameStart = session.latestWeightSequence * 4 + 1;
        final eventId =
            'fixture-add-${session.sessionId}-${firstWeightSequence}-${foodId}-${addedMassG.toInt()}g';
        return MealObservationCommand(
          eventId: eventId,
          idempotencyKey: 'fixture-add-key-$eventId',
          deviceId: session.deviceId,
          expectedRevision: session.revision,
          beforeWeight: _fixtureWeight(
            firstWeightSequence,
            session.netMassG,
            now,
          ),
          captureWeights: [
            _fixtureWeight(
              firstWeightSequence + 1,
              newTotalG,
              now.add(const Duration(milliseconds: 100)),
            ),
            _fixtureWeight(
              firstWeightSequence + 2,
              newTotalG,
              now.add(const Duration(milliseconds: 200)),
            ),
          ],
          afterWeight: _fixtureWeight(
            firstWeightSequence + 3,
            newTotalG,
            now.add(const Duration(milliseconds: 300)),
          ),
          beforeFrames: [
            _fixtureFrame(
              frameStart,
              now.add(const Duration(milliseconds: 40)),
            ),
            _fixtureFrame(
              frameStart + 1,
              now.add(const Duration(milliseconds: 80)),
            ),
          ],
          afterFrames: [
            _fixtureFrame(
              frameStart + 2,
              now.add(const Duration(milliseconds: 220)),
              foodId: foodId,
            ),
            _fixtureFrame(
              frameStart + 3,
              now.add(const Duration(milliseconds: 260)),
              foodId: foodId,
            ),
          ],
        );
      });
      final updated = await widget.api.submitObservation(
        session.sessionId,
        command,
      );
      if (updated.sessionId != session.sessionId) {
        throw const FormatException(
          'The service returned a different fixture session.',
        );
      }
      _pendingFixtureObservations.remove(actionKey);
      _adoptFixtureSnapshot(updated);
    } catch (error) {
      await _refreshFixtureSession();
      _reportFixtureFailure(error);
    } finally {
      if (mounted) setState(() => _fixtureBusy = false);
    }
  }

  WeightReading _fixtureWeight(
    int sequence,
    double massG,
    DateTime receivedAt,
  ) => WeightReading(
    deviceId: 'fixture-scale',
    bootId: 'fixture-scale-boot',
    sequence: sequence,
    deviceMonotonicMs: sequence * 1000,
    hostReceivedAt: receivedAt,
    rawCounts: (massG * 100).round(),
    filteredCounts: massG * 100,
    calibratedGrams: massG,
    stabilityState: 'stable',
    calibrationStatus: 'valid',
    calibrationVersion: 'fixture-cal-v1',
    tareStatus: 'tared',
  );

  CameraFrame _fixtureFrame(
    int sequence,
    DateTime capturedAt, {
    String? foodId,
  }) {
    final bootId = 'fixture-camera-boot';
    final frameId = '$bootId:$sequence';
    return CameraFrame(
      cameraId: 'fixture-camera',
      bootId: bootId,
      sequence: sequence,
      frameId: frameId,
      capturedAt: capturedAt,
      width: 200,
      height: 200,
      detections: foodId == null
          ? const []
          : [
              FoodDetection(
                foodId: foodId,
                box: const [20, 20, 80, 80],
                score: 0.99,
                frameId: frameId,
                capturedAt: capturedAt,
              ),
            ],
    );
  }

  void _adoptFixtureSnapshot(MealSessionSnapshot updated) {
    if (!mounted) return;
    if (_watchingSessionId != updated.sessionId) {
      _watchSession(updated.sessionId, updated.revision);
    }
    setState(() {
      _liveSession = updated;
      _sessionReloadGeneration++;
      _eventReloadGeneration++;
    });
  }

  Future<void> _refreshFixtureSession() async {
    try {
      final snapshot = await widget.api.currentSession();
      if (!mounted || snapshot == null) return;
      _adoptFixtureSnapshot(snapshot);
    } catch (_) {
      // Keep the original command so an explicit retry reuses its idempotency key.
    }
  }

  void _reportFixtureFailure(Object error) {
    if (!mounted) return;
    final message = error is ApiClientException
        ? error.message
        : 'The fixture action could not be confirmed. Refresh before retrying.';
    setState(() => _fixtureActionError = message);
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  void _watchSession(String sessionId, int initialRevision) {
    if (_watchingSessionId == sessionId) return;
    unawaited(_sessionSubscription?.cancel());
    _watchingSessionId = sessionId;
    _lastRevision = initialRevision;
    _liveSession = null;
    _liveEvents.clear();
    _pendingResolutions.clear();
    _liveConnected = false;
    _liveError = null;
    _savedSessionId = null;
    _pendingSaveSessionId = null;
    _pendingSaveCommand = null;
    try {
      _sessionSubscription = widget.api
          .watchSession(sessionId)
          .listen(
            (update) => _applySessionUpdate(sessionId, update),
            onError: (Object _) {
              if (!mounted || _watchingSessionId != sessionId) return;
              setState(() {
                _liveConnected = false;
                _liveError = 'Live updates are unavailable. The session snapshot remains readable.';
              });
            },
          );
    } catch (_) {
      _liveError = 'Live updates are unavailable. The session snapshot remains readable.';
    }
  }

  void _applySessionUpdate(String sessionId, SessionUpdate update) {
    if (!mounted || _watchingSessionId != sessionId) return;
    final snapshot = update.snapshot;
    if (snapshot != null) {
      if (snapshot.sessionId != sessionId || update.revision < _lastRevision) {
        return;
      }
      setState(() {
        _lastRevision = update.revision;
        _liveSession = snapshot;
        _liveConnected = true;
        _liveError = null;
      });
      return;
    }
    final event = update.event;
    if (event == null || update.revision <= _lastRevision) return;
    setState(() {
      _lastRevision = update.revision;
      _liveEvents[event.eventId] = event;
      _liveConnected = true;
      _liveError = null;
    });
    unawaited(_refreshSnapshotAfterEvent(sessionId, update.revision));
  }

  Future<void> _refreshSnapshotAfterEvent(
    String sessionId,
    int eventRevision,
  ) async {
    try {
      final snapshot = await widget.api.currentSession();
      if (!mounted ||
          _watchingSessionId != sessionId ||
          snapshot == null ||
          snapshot.sessionId != sessionId ||
          snapshot.revision < eventRevision ||
          snapshot.revision < _lastRevision) {
        return;
      }
      setState(() => _liveSession = snapshot);
    } catch (_) {
      if (!mounted || _watchingSessionId != sessionId) return;
      setState(() {
        _liveError = 'A live event arrived, but the latest session state could not be refreshed.';
      });
    }
  }

  MealSaveCommand _saveCommandFor(
    MealSessionSnapshot session,
    String timezoneName,
  ) {
    if (_pendingSaveSessionId == session.sessionId &&
        _pendingSaveCommand != null) {
      return _pendingSaveCommand!;
    }
    final suffix =
        '${DateTime.now().microsecondsSinceEpoch}-${Random.secure().nextInt(1 << 20)}';
    final command = MealSaveCommand(
      saveId: 'save-$suffix',
      idempotencyKey: 'save-key-$suffix',
      expectedRevision: session.revision,
      savedAt: DateTime.now().toUtc(),
      timezoneName: timezoneName,
    );
    _pendingSaveSessionId = session.sessionId;
    _pendingSaveCommand = command;
    return command;
  }

  Future<void> _save(MealSessionSnapshot session) async {
    if (_saving) return;
    setState(() => _saving = true);
    try {
      final goals = await widget.api.goals();
      await widget.api.saveMeal(
        session.sessionId,
        _saveCommandFor(session, goals.timezoneName),
      );
      _pendingSaveSessionId = null;
      _pendingSaveCommand = null;
      if (mounted) setState(() => _savedSessionId = session.sessionId);
      widget.onSaved();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Meal saved by the local service.')),
        );
      }
    } on ApiClientException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _refreshReviewState(String sessionId) async {
    try {
      final snapshot = await widget.api.currentSession();
      final latestEvents = await widget.api.events(sessionId);
      if (!mounted || _watchingSessionId != sessionId) return;
      setState(() {
        if (snapshot != null && snapshot.sessionId == sessionId) {
          if (_liveSession == null ||
              snapshot.revision >= _liveSession!.revision) {
            _liveSession = snapshot;
          }
        } else {
          _liveSession = null;
          _watchingSessionId = null;
          unawaited(_sessionSubscription?.cancel());
          _sessionSubscription = null;
        }
        for (final event in latestEvents) {
          _liveEvents[event.eventId] = event;
          if (event.status != 'unresolved') {
            _pendingResolutions.remove(event.eventId);
          }
        }
        _sessionReloadGeneration++;
        _eventReloadGeneration++;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _sessionReloadGeneration++;
        _eventReloadGeneration++;
      });
    }
  }

  Future<void> _reviewEvent(
    MealSessionSnapshot session,
    MealEvent event,
  ) async {
    if (_resolvingEventId != null ||
        session.status != 'review_required' ||
        event.status != 'unresolved' ||
        event.deltaMassG == 0) {
      return;
    }

    setState(() => _resolvingEventId = event.eventId);
    try {
      var pending = _pendingResolutions[event.eventId];
      if (pending != null &&
          pending.command.expectedRevision != session.revision) {
        _pendingResolutions.remove(event.eventId);
        pending = null;
      }
      if (pending == null) {
        final selectedFood = await showDialog<FoodCatalogItem>(
          context: context,
          builder: (context) => _FoodCatalogPicker(
            api: widget.api,
            deltaMassG: event.deltaMassG,
            attributedMassG: session.attributedMassG,
          ),
        );
        if (!mounted || selectedFood == null) return;
        final suffix =
            '${DateTime.now().microsecondsSinceEpoch}-${Random.secure().nextInt(1 << 20)}';
        pending = _PendingEventResolution(
          command: EventResolutionCommand(
            foodId: selectedFood.foodId,
            resolutionId: 'resolve-$suffix',
            idempotencyKey: 'resolve-key-$suffix',
            expectedRevision: session.revision,
            resolvedAt: DateTime.now().toUtc(),
          ),
        );
        _pendingResolutions[event.eventId] = pending;
      }

      final updated = await widget.api.resolveEvent(
        session.sessionId,
        event.eventId,
        pending.command,
      );
      if (updated.sessionId != session.sessionId) {
        throw const FormatException(
          'The service returned a different session.',
        );
      }
      _pendingResolutions.remove(event.eventId);
      if (mounted &&
          (_liveSession == null ||
              updated.revision >= _liveSession!.revision)) {
        setState(() => _liveSession = updated);
      }
      await _refreshReviewState(session.sessionId);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Measured change assigned. Review the updated meal.'),
          ),
        );
      }
    } on ApiClientException catch (error) {
      await _refreshReviewState(session.sessionId);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
    } on FormatException {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('The service returned an invalid session.'),
          ),
        );
      }
    } catch (_) {
      await _refreshReviewState(session.sessionId);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'The review could not be confirmed. Refresh the session before trying again.',
            ),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _resolvingEventId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<ServiceHealth>(
      future: _healthFuture,
      builder: (context, healthSnapshot) {
        final isFixture = healthSnapshot.data?.mode == 'fixture';
        return ListView(
          padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
          children: [
            _PageTitle(
              eyebrow: isFixture
                  ? 'FIXTURE MODE · SYNTHETIC INPUTS'
                  : 'MEAL SESSION · LIVE SERVICE',
              title: 'Add to your plate.',
              description: isFixture
                  ? 'Explore the meal flow with labelled fixture measurements and real sourced nutrition records.'
                  : 'Only service-confirmed weight and event state can enter a real meal.',
            ),
            const SizedBox(height: 18),
            if (isFixture) ...[
              _Panel(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      Icons.science_outlined,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(width: 12),
                    const Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _DataLabel(label: 'FIXTURE DEMO'),
                          SizedBox(height: 5),
                          Text(
                            'Weight and food detections below are synthetic. No physical scale or camera is contacted.',
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
            ],
            if (_fixtureActionError != null) ...[
              _InlineMessage(message: _fixtureActionError!, isError: true),
              const SizedBox(height: 12),
            ],
            _ReloadFutureBuilder<MealSessionSnapshot?>(
              load: widget.api.currentSession,
              reloadKey: '${widget.api.endpoint}:$_sessionReloadGeneration',
              builder: (context, snapshot, retry) {
                if (snapshot.hasError) return _LoadError(onRetry: retry);
                if (snapshot.connectionState != ConnectionState.done)
                  return const _LoadingPanel(
                    label: 'Checking the active session…',
                  );
                final session = snapshot.data;
                if (session == null) {
                  if (isFixture) {
                    return _Panel(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'No fixture meal is active.',
                            style: Theme.of(context).textTheme.titleLarge,
                          ),
                          const SizedBox(height: 8),
                          const Text(
                            'Starting this demo registers a fixture scale and creates a separate synthetic session in the fixture database.',
                          ),
                          const SizedBox(height: 14),
                          FilledButton.icon(
                            key: const ValueKey('fixture-start-session'),
                            onPressed: _fixtureBusy
                                ? null
                                : _startFixtureSession,
                            icon: _fixtureBusy
                                ? const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                    ),
                                  )
                                : const Icon(Icons.play_arrow_rounded),
                            label: Text(
                              _fixtureBusy
                                  ? 'Starting…'
                                  : 'Start fixture session',
                            ),
                          ),
                        ],
                      ),
                    );
                  }
                  return const _InformationPanel(
                    icon: Icons.scale_outlined,
                    title: 'No active meal session',
                    body: 'A registered scale and camera source are not connected. Tare and food-entry controls stay unavailable until the backend receives validated measurements.',
                  );
                }
                _watchSession(session.sessionId, session.revision);
                final live = _liveSession;
                final current =
                    live != null &&
                        live.sessionId == session.sessionId &&
                        live.revision >= session.revision
                    ? live
                    : session;
                final status = current.status;
                final tareAcknowledged = current.tareAcknowledged;
                final unresolved = current.unresolvedMassG;
                final net = current.netMassG;
                final canSave =
                    tareAcknowledged &&
                    net > 0 &&
                    unresolved.abs() <= 0.5 &&
                    (status == 'ready' || status == 'review_required');
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _Panel(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const _DataLabel(label: 'SERVICE SESSION'),
                          const SizedBox(height: 8),
                          Text(
                            status.replaceAll('_', ' '),
                            style: Theme.of(context).textTheme.titleLarge,
                          ),
                          const SizedBox(height: 8),
                          Text(
                            'Revision ${current.revision} · ${_displayNumber(net)} g',
                            style: Theme.of(context).textTheme.bodyMedium,
                          ),
                          Text(
                            '${_displayNumber(unresolved)} g unresolved',
                            style: Theme.of(context).textTheme.bodyMedium,
                          ),
                          _StateLine(
                            label: 'Live updates',
                            state: _liveError != null
                                ? 'unavailable'
                                : _liveConnected
                                ? 'connected'
                                : 'connecting',
                          ),
                          if (_liveError != null) ...[
                            const SizedBox(height: 4),
                            Text(
                              _liveError!,
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                          ],
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                    _ActiveMealSummary(session: current),
                    const SizedBox(height: 12),
                    if (isFixture && status == 'awaiting_tare')
                      _Panel(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Fixture empty-plate tare',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            const SizedBox(height: 6),
                            const Text(
                              'This sends a labelled synthetic zero reading to the fixture service.',
                            ),
                            const SizedBox(height: 12),
                            FilledButton.icon(
                              key: const ValueKey('fixture-tare'),
                              onPressed: _fixtureBusy
                                  ? null
                                  : () => _tareFixtureSession(current),
                              icon: _fixtureBusy
                                  ? const SizedBox(
                                      width: 18,
                                      height: 18,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : const Icon(Icons.scale_outlined),
                              label: Text(
                                _fixtureBusy
                                    ? 'Applying…'
                                    : 'Apply fixture tare',
                              ),
                            ),
                          ],
                        ),
                      ),
                    if (isFixture &&
                        status == 'ready' &&
                        tareAcknowledged &&
                        _savedSessionId != current.sessionId)
                      _Panel(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Add a fixture food',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            const SizedBox(height: 6),
                            const Text(
                              'Each action submits a synthetic stable weight change and two matching demo detections.',
                            ),
                            const SizedBox(height: 10),
                            FilledButton.tonal(
                              key: const ValueKey('fixture-add-apple-100g'),
                              onPressed: _fixtureBusy
                                  ? null
                                  : () => _addFixtureFood(
                                      current,
                                      'apple_raw',
                                      100,
                                    ),
                              child: const Text('Add 100 g raw apple'),
                            ),
                            FilledButton.tonal(
                              key: const ValueKey('fixture-add-apple-50g'),
                              onPressed: _fixtureBusy
                                  ? null
                                  : () => _addFixtureFood(
                                      current,
                                      'apple_raw',
                                      50,
                                    ),
                              child: const Text('Add 50 g raw apple again'),
                            ),
                            FilledButton.tonal(
                              key: const ValueKey('fixture-add-strawberry-80g'),
                              onPressed: _fixtureBusy
                                  ? null
                                  : () => _addFixtureFood(
                                      current,
                                      'strawberry_raw',
                                      80,
                                    ),
                              child: const Text('Add 80 g strawberry'),
                            ),
                          ],
                        ),
                      ),
                    if (isFixture &&
                        (status == 'awaiting_tare' || status == 'ready'))
                      const SizedBox(height: 12),
                    if (_savedSessionId == current.sessionId)
                      const _InformationPanel(
                        icon: Icons.check_circle_outline_rounded,
                        title: 'Meal saved',
                        body:
                            'The local service confirmed this meal was saved.',
                      )
                    else if (status == 'awaiting_tare' && !isFixture)
                      const _InformationPanel(
                        icon: Icons.pan_tool_alt_outlined,
                        title: 'Waiting for a verified tare',
                        body: 'The service has no validated live scale source. This app will not send a guessed zero or create a tare from a button press.',
                      )
                    else if (status == 'awaiting_tare')
                      const SizedBox.shrink()
                    else if (canSave)
                      FilledButton.icon(
                        key: const ValueKey('save-live-meal'),
                        onPressed: _saving ? null : () => _save(current),
                        icon: const Icon(Icons.bookmark_add_outlined),
                        label: Text(_saving ? 'Saving…' : 'Save verified meal'),
                      )
                    else
                      const _InlineMessage(
                        message: 'The current revision still needs a valid review or has unresolved mass. The service will decide whether saving is allowed.',
                        isError: false,
                      ),
                    const SizedBox(height: 12),
                    _ReloadFutureBuilder<List<MealEvent>>(
                      load: () => widget.api.events(session.sessionId),
                      reloadKey: '${session.sessionId}:$_eventReloadGeneration',
                      builder: (context, events, retry) {
                        if (events.hasError) return _LoadError(onRetry: retry);
                        if (!events.hasData) {
                          if (events.connectionState != ConnectionState.done) {
                            return const _LoadingPanel(
                              label: 'Loading meal events…',
                            );
                          }
                          if (_liveEvents.isEmpty) {
                            return const _InformationPanel(
                              icon: Icons.event_note_outlined,
                              title: 'No confirmed food events yet',
                              body: 'This session has no saved detection and weight events to review.',
                            );
                          }
                        }
                        final byId = <String, MealEvent>{
                          ..._liveEvents,
                          for (final event in events.data ?? <MealEvent>[])
                            event.eventId: event,
                        };
                        if (byId.isEmpty) {
                          return const _InformationPanel(
                            icon: Icons.event_note_outlined,
                            title: 'No confirmed food events yet',
                            body: 'This session has no saved detection and weight events to review.',
                          );
                        }
                        final displayedEvents = byId.values.toList()
                          ..sort(
                            (left, right) =>
                                left.revision.compareTo(right.revision),
                          );
                        return _Panel(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Recent service events',
                                style: Theme.of(context).textTheme.titleLarge,
                              ),
                              const SizedBox(height: 8),
                              ...displayedEvents.map((event) {
                                final canReview =
                                    current.status == 'review_required' &&
                                    event.status == 'unresolved' &&
                                    event.deltaMassG != 0;
                                final isResolving =
                                    _resolvingEventId == event.eventId;
                                final canRetry =
                                    _pendingResolutions[event.eventId]
                                        ?.command
                                        .expectedRevision ==
                                    current.revision;
                                return Padding(
                                  padding: const EdgeInsets.symmetric(
                                    vertical: 4,
                                  ),
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      ListTile(
                                        key: ValueKey(
                                          'session-event-${event.eventId}',
                                        ),
                                        contentPadding: EdgeInsets.zero,
                                        title: Text(
                                          event.foodId ??
                                              (event.status == 'unresolved'
                                                  ? 'Unassigned measured change'
                                                  : event.kind),
                                        ),
                                        subtitle: Text(
                                          '${event.kind} · ${event.status} · revision ${event.revision}',
                                        ),
                                        trailing: Text(
                                          '${event.deltaMassG > 0 ? '+' : ''}${_displayNumber(event.deltaMassG)} g',
                                        ),
                                      ),
                                      if (canReview)
                                        Align(
                                          alignment: Alignment.centerRight,
                                          child: TextButton.icon(
                                            key: ValueKey(
                                              'review-event-${event.eventId}',
                                            ),
                                            onPressed: _resolvingEventId == null
                                                ? () => _reviewEvent(
                                                    current,
                                                    event,
                                                  )
                                                : null,
                                            icon: isResolving
                                                ? const Icon(
                                                    Icons.hourglass_top_rounded,
                                                  )
                                                : const Icon(
                                                    Icons.fact_check_outlined,
                                                  ),
                                            label: Text(
                                              isResolving
                                                  ? 'Reviewing…'
                                                  : canRetry
                                                  ? 'Retry assignment'
                                                  : 'Review measured change',
                                            ),
                                          ),
                                        ),
                                    ],
                                  ),
                                );
                              }),
                            ],
                          ),
                        );
                      },
                    ),
                  ],
                );
              },
            ),
          ],
        );
      },
    );
  }
}

class _ActiveMealSummary extends StatelessWidget {
  const _ActiveMealSummary({required this.session});

  final MealSessionSnapshot session;

  @override
  Widget build(BuildContext context) {
    final ingredients = session.ingredients.entries.toList(growable: false)
      ..sort((left, right) => left.key.compareTo(right.key));
    final massByFood = ingredients.isEmpty
        ? session.attributedMassG
        : {for (final entry in ingredients) entry.key: entry.value.massG};
    final massEntries = massByFood.entries.toList(growable: false)
      ..sort((left, right) => left.key.compareTo(right.key));
    return _Panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const _DataLabel(label: 'MEASURED INGREDIENTS'),
          const SizedBox(height: 10),
          Center(child: SnFoodPlate(ingredients: massByFood, size: 232)),
          const SizedBox(height: 4),
          Text(
            'Illustrative placement only; the scale provides the grams.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 12),
          if (massByFood.isEmpty)
            Text(
              'No confirmed food additions yet.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            )
          else
            ...massEntries.map((entry) {
              final ingredient = session.ingredients[entry.key];
              final energy = ingredient?.energyKcal;
              final provenance = ingredient?.sourceRecordId;
              return Padding(
                padding: const EdgeInsets.symmetric(vertical: 5),
                child: Row(
                  children: [
                    SnFoodVector(foodId: entry.key, size: 42),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            foodDisplayName(entry.key),
                            style: Theme.of(context).textTheme.titleSmall,
                          ),
                          if (foodIllustrationFor(entry.key) != null)
                            Text(
                              entry.key,
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          Text(
                            energy == null
                                ? 'Energy unavailable'
                                : 'Estimated ${_displayNumber(energy)} kcal',
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                          if (provenance != null)
                            Text(
                              'Record $provenance',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                        ],
                      ),
                    ),
                    Text(
                      '${_displayNumber(entry.value)} g',
                      style: Theme.of(context).textTheme.titleSmall,
                    ),
                  ],
                ),
              );
            }),
          const SizedBox(height: 10),
          if (session.nutritionComplete)
            _SessionNutritionSummary(session: session)
          else if (massByFood.isNotEmpty)
            _InlineMessage(
              message: session.unresolvedMassG.abs() > 0.0005
                  ? 'Complete nutrition totals stay hidden while mass is unresolved.'
                  : 'Complete nutrition totals are unavailable from the current verified records.',
              isError: false,
            ),
        ],
      ),
    );
  }
}

class _SessionNutritionSummary extends StatelessWidget {
  const _SessionNutritionSummary({required this.session});

  final MealSessionSnapshot session;

  @override
  Widget build(BuildContext context) {
    String amount(String key, String unit) {
      final value = session.nutrientTotals[key];
      return value == null ? '—' : '${_displayNumber(value)} $unit';
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _DataLabel(label: 'ESTIMATED NUTRITION'),
        const SizedBox(height: 8),
        Wrap(
          spacing: 12,
          runSpacing: 6,
          children: [
            Text('Energy ${amount('energy_kcal', 'kcal')}'),
            Text('Protein ${amount('protein_g', 'g')}'),
            Text('Carbs ${amount('carbohydrate_g', 'g')}'),
            Text('Fat ${amount('fat_g', 'g')}'),
          ],
        ),
        const SizedBox(height: 6),
        Text(
          'Calculated by the local service from the current verified nutrition records.',
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ],
    );
  }
}

class _PendingEventResolution {
  const _PendingEventResolution({required this.command});

  final EventResolutionCommand command;
}

class _FoodCatalogPicker extends StatefulWidget {
  const _FoodCatalogPicker({
    required this.api,
    required this.deltaMassG,
    required this.attributedMassG,
  });

  final SmartNutriApi api;
  final double deltaMassG;
  final Map<String, double> attributedMassG;

  @override
  State<_FoodCatalogPicker> createState() => _FoodCatalogPickerState();
}

class _FoodCatalogPickerState extends State<_FoodCatalogPicker> {
  final TextEditingController _queryController = TextEditingController();
  List<FoodCatalogItem> _foods = const [];
  bool _loading = true;
  String? _error;
  int _requestGeneration = 0;

  @override
  void initState() {
    super.initState();
    unawaited(_search());
  }

  @override
  void dispose() {
    _queryController.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    final generation = ++_requestGeneration;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final foods = await widget.api.catalog(
        query: _queryController.text.trim(),
        limit: 50,
      );
      if (!mounted || generation != _requestGeneration) return;
      setState(() {
        _foods = foods;
        _loading = false;
      });
    } on ApiClientException catch (error) {
      if (!mounted || generation != _requestGeneration) return;
      setState(() {
        _error = error.message;
        _loading = false;
      });
    } catch (_) {
      if (!mounted || generation != _requestGeneration) return;
      setState(() {
        _error = 'The verified catalog could not be loaded.';
        _loading = false;
      });
    }
  }

  bool _wouldGoNegative(FoodCatalogItem food) =>
      widget.deltaMassG + (widget.attributedMassG[food.foodId] ?? 0) < -0.0005;

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Review measured change'),
    content: SizedBox(
      width: 480,
      height: 420,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Assign the full ${widget.deltaMassG > 0 ? '+' : ''}${_displayNumber(widget.deltaMassG)} g measured change to one verified food. The measured mass will not be changed.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _queryController,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _search(),
            decoration: InputDecoration(
              labelText: 'Search verified food IDs',
              suffixIcon: IconButton(
                tooltip: 'Search catalog',
                onPressed: _loading ? null : _search,
                icon: const Icon(Icons.search),
              ),
            ),
          ),
          const SizedBox(height: 8),
          if (_error != null)
            Expanded(
              child: Center(child: Text(_error!, textAlign: TextAlign.center)),
            )
          else if (_loading)
            const Expanded(child: Center(child: CircularProgressIndicator()))
          else if (_foods.isEmpty)
            const Expanded(
              child: Center(
                child: Text('No verified catalog foods match this search.'),
              ),
            )
          else
            Expanded(
              child: ListView.separated(
                itemCount: _foods.length,
                separatorBuilder: (_, _) => const Divider(height: 1),
                itemBuilder: (context, index) {
                  final food = _foods[index];
                  final insufficientMass = _wouldGoNegative(food);
                  final energy = food.energyKcalPer100G;
                  final provenance = <String>[
                    food.foodId,
                    if (food.mappingStatus == 'provisional')
                      'provisional canonical mapping',
                    food.source,
                    food.sourceRecordId ?? 'verified record',
                    if (food.preparation != null) food.preparation!,
                    if (food.sourceDescription != null) food.sourceDescription!,
                    if (food.ediblePortionAssumption != null)
                      food.ediblePortionAssumption!,
                    energy == null
                        ? 'energy unavailable'
                        : '${_displayNumber(energy)} kcal / 100 g',
                  ].join(' · ');
                  return ListTile(
                    key: ValueKey('catalog-food-${food.foodId}'),
                    enabled: !insufficientMass,
                    leading: SnFoodVector(foodId: food.foodId, size: 38),
                    title: Text(foodDisplayName(food.foodId)),
                    subtitle: Text(
                      '$provenance${insufficientMass ? '\nAttributed mass is insufficient for this removal.' : ''}',
                    ),
                    isThreeLine: insufficientMass || food.preparation != null,
                    onTap: insufficientMass
                        ? null
                        : () => Navigator.of(context).pop(food),
                  );
                },
              ),
            ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.of(context).pop(),
        child: const Text('Cancel'),
      ),
    ],
  );
}

class ConnectedDiaryScreen extends StatelessWidget {
  const ConnectedDiaryScreen({
    required this.api,
    required this.reloadKey,
    required this.onChanged,
    super.key,
  });

  final SmartNutriApi api;
  final int reloadKey;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return ListView(
      key: ValueKey('connected-diary-$reloadKey'),
      padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
      children: [
        const _PageTitle(
          eyebrow: 'SAVED MEALS',
          title: 'Your diary.',
          description: 'Only meals persisted by your account are listed here.',
        ),
        const SizedBox(height: 18),
        _ReloadFutureBuilder<List<SavedMeal>>(
          load: () => api.history(),
          reloadKey: reloadKey,
          builder: (context, snapshot, retry) {
            if (snapshot.hasError) return _LoadError(onRetry: retry);
            if (!snapshot.hasData)
              return const _LoadingPanel(label: 'Loading your diary…');
            final meals = snapshot.data!
                .where((meal) => !meal.isDeleted)
                .toList(growable: false);
            if (meals.isEmpty) {
              return const _InformationPanel(
                icon: Icons.menu_book_outlined,
                title: 'No saved meals yet',
                body: 'When a verified session is saved by the service, its measured mass and available nutrition appear here.',
              );
            }
            return Column(
              children: meals
                  .map(
                    (meal) => _MealHistoryCard(
                      api: api,
                      meal: meal,
                      onChanged: onChanged,
                    ),
                  )
                  .toList(),
            );
          },
        ),
      ],
    );
  }
}

class _MealHistoryCard extends StatelessWidget {
  const _MealHistoryCard({
    required this.api,
    required this.meal,
    required this.onChanged,
  });

  final SmartNutriApi api;
  final SavedMeal meal;
  final VoidCallback onChanged;

  Future<void> _openDetails(BuildContext context) async {
    try {
      final detail = await api.meal(meal.mealId);
      if (!context.mounted) return;
      final changed = await Navigator.of(context).push<bool>(
        MaterialPageRoute<bool>(
          builder: (context) => _SavedMealDetailScreen(
            api: api,
            initialMeal: detail,
            onChanged: onChanged,
          ),
        ),
      );
      if (changed == true) onChanged();
    } on ApiClientException catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(error.message)));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final ingredients = meal.ingredients;
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: _Panel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    '${_displayNumber(meal.netMassG)} g meal',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
                _Pill(label: meal.nutritionComplete ? 'COMPLETE' : 'PARTIAL'),
              ],
            ),
            const SizedBox(height: 7),
            if (ingredients.isEmpty)
              Text(
                'Ingredient details unavailable',
                style: Theme.of(context).textTheme.bodyMedium,
              )
            else
              Row(
                children: [
                  SnFoodPlate(
                    size: 112,
                    ingredients: {
                      for (final ingredient in ingredients.values)
                        ingredient.foodId: ingredient.massG,
                    },
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          ingredients.values
                              .map((item) => _foodLabel(item.foodId))
                              .join(' · '),
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                        const SizedBox(height: 5),
                        Text(
                          'Illustrative placement. Recorded grams and sources are shown in saved details.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            const SizedBox(height: 12),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                key: ValueKey('meal-detail-${meal.mealId}'),
                onPressed: () => _openDetails(context),
                icon: const Icon(Icons.receipt_long_outlined),
                label: const Text('View saved details'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SavedMealDetailScreen extends StatefulWidget {
  const _SavedMealDetailScreen({
    required this.api,
    required this.initialMeal,
    required this.onChanged,
  });

  final SmartNutriApi api;
  final SavedMeal initialMeal;
  final VoidCallback onChanged;

  @override
  State<_SavedMealDetailScreen> createState() => _SavedMealDetailScreenState();
}

class _SavedMealDetailScreenState extends State<_SavedMealDetailScreen> {
  late SavedMeal _meal;
  final Map<String, TextEditingController> _massControllers = {};
  bool _editing = false;
  bool _busy = false;
  String? _error;
  MealEditCommand? _pendingEdit;
  MealDeleteCommand? _pendingDelete;

  @override
  void initState() {
    super.initState();
    _meal = widget.initialMeal;
    _resetMassControllers();
  }

  @override
  void dispose() {
    for (final controller in _massControllers.values) {
      controller.removeListener(_onMassChanged);
      controller.dispose();
    }
    super.dispose();
  }

  void _resetMassControllers() {
    final ingredientIds = _meal.ingredients.keys.toSet();
    final removedIds = _massControllers.keys
        .where((foodId) => !ingredientIds.contains(foodId))
        .toList(growable: false);
    for (final foodId in removedIds) {
      final controller = _massControllers.remove(foodId)!;
      controller.removeListener(_onMassChanged);
      controller.dispose();
    }
    for (final ingredient in _meal.ingredients.values) {
      final text = _gramsInput(ingredient.massG);
      final controller = _massControllers.putIfAbsent(
        ingredient.foodId,
        () => TextEditingController()..addListener(_onMassChanged),
      );
      controller.removeListener(_onMassChanged);
      controller.value = TextEditingValue(
        text: text,
        selection: TextSelection.collapsed(offset: text.length),
      );
      controller.addListener(_onMassChanged);
    }
  }

  void _onMassChanged() {
    if (!mounted) return;
    setState(() {
      _pendingEdit = null;
      _error = null;
    });
  }

  String _gramsInput(double grams) {
    if (grams == 0) return '0';
    return grams.toStringAsFixed(3).replaceFirst(RegExp(r'\.?0+$'), '');
  }

  Map<String, double>? _currentMasses() {
    final values = <String, double>{};
    for (final entry in _massControllers.entries) {
      final text = entry.value.text.trim();
      if (!RegExp(r'^(?:\d+(?:\.\d{0,3})?|\.\d{1,3})$').hasMatch(text)) {
        return null;
      }
      final grams = double.tryParse(text);
      if (grams == null || !grams.isFinite || grams < 0) return null;
      values[entry.key] = grams;
    }
    return values.isEmpty ? null : values;
  }

  double? get _editedMassTotal {
    final values = _currentMasses();
    if (values == null) return null;
    return values.values.fold<double>(0, (total, grams) => total + grams);
  }

  String? get _massValidationError {
    final total = _editedMassTotal;
    if (total == null) return 'Enter a nonnegative amount for every food.';
    if (total > _meal.netMassG + 0.000001) {
      return 'Ingredient amounts cannot exceed the measured food weight.';
    }
    final difference = total + _meal.unresolvedMassG - _meal.netMassG;
    if (difference.abs() > 0.5) {
      return 'Keep the correction within 0.5 g of the measured total.';
    }
    return null;
  }

  bool get _canSaveEdit => !_busy;

  String _requestId(String action) =>
      '$action-${_meal.revision}-${DateTime.now().toUtc().microsecondsSinceEpoch}';

  void _beginEdit() {
    setState(() {
      _resetMassControllers();
      _editing = true;
      _error = null;
      _pendingEdit = null;
    });
  }

  void _cancelEdit() {
    setState(() {
      _resetMassControllers();
      _editing = false;
      _error = null;
      _pendingEdit = null;
    });
  }

  Future<void> _saveEdit() async {
    final values = _currentMasses();
    final validationError = _massValidationError;
    if (_busy) return;
    if (values == null || validationError != null) {
      setState(() {
        _error =
            validationError ?? 'Enter a nonnegative amount for every food.';
      });
      return;
    }
    final command = _pendingEdit ??= MealEditCommand(
      correctionId: _requestId('correction'),
      idempotencyKey: _requestId('edit'),
      expectedRevision: _meal.revision,
      editedAt: DateTime.now().toUtc(),
      ingredientsG: Map<String, double>.unmodifiable(values),
    );
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final updated = await widget.api.editMeal(_meal.mealId, command);
      if (!mounted) return;
      setState(() {
        _meal = updated;
        _editing = false;
        _busy = false;
        _error = null;
        _pendingEdit = null;
        _resetMassControllers();
      });
      widget.onChanged();
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('Meal changes saved')));
    } on ApiClientException catch (error) {
      if (!mounted) return;
      if (error.statusCode == 409) {
        await _reloadLatestVersion();
        return;
      }
      setState(() {
        _busy = false;
        _error = error.message;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = 'The local service could not update this meal.';
      });
    }
  }

  Future<void> _deleteMeal() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Delete this meal?'),
        content: const Text(
          'It will be removed from your diary and daily totals.',
        ),
        actions: [
          TextButton(
            key: const ValueKey('meal-delete-cancel'),
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Keep meal'),
          ),
          FilledButton(
            key: const ValueKey('meal-delete-confirm'),
            style: FilledButton.styleFrom(
              backgroundColor: SnColors.error,
              foregroundColor: SnColors.canvas,
            ),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete meal'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    final command = _pendingDelete ??= MealDeleteCommand(
      deletionId: _requestId('deletion'),
      idempotencyKey: _requestId('delete'),
      expectedRevision: _meal.revision,
      deletedAt: DateTime.now().toUtc(),
    );
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final deleted = await widget.api.deleteMeal(_meal.mealId, command);
      if (!mounted) return;
      if (!deleted.isDeleted) {
        setState(() {
          _busy = false;
          _error = 'The service did not confirm that this meal was deleted.';
        });
        return;
      }
      Navigator.of(context).pop(true);
    } on ApiClientException catch (error) {
      if (!mounted) return;
      if (error.statusCode == 409) {
        await _reloadLatestVersion();
        return;
      }
      setState(() {
        _busy = false;
        _error = error.message;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = 'The local service could not delete this meal.';
      });
    }
  }

  Future<void> _reloadLatestVersion() async {
    try {
      final latest = await widget.api.meal(_meal.mealId);
      if (!mounted) return;
      if (latest.isDeleted) {
        Navigator.of(context).pop(true);
        return;
      }
      setState(() {
        _meal = latest;
        _editing = false;
        _busy = false;
        _pendingEdit = null;
        _pendingDelete = null;
        _error = 'This meal changed elsewhere. The latest revision is loaded; review it before editing again.';
        _resetMassControllers();
      });
    } on ApiClientException catch (error) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = error.message;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _error = 'The latest meal revision could not be loaded.';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final nutrients = _meal.nutrientTotals.entries.toList()
      ..sort((left, right) => left.key.compareTo(right.key));
    final ingredients = _meal.ingredients.values.toList()
      ..sort((left, right) => left.foodId.compareTo(right.foodId));
    final title = ingredients.isEmpty
        ? 'Meal details'
        : ingredients.map((item) => _foodLabel(item.foodId)).join(' · ');

    return Scaffold(
      appBar: AppBar(
        title: const Text('Saved meal'),
        actions: [
          if (!_editing && !_meal.isDeleted && ingredients.isNotEmpty)
            IconButton(
              key: const ValueKey('meal-detail-edit'),
              tooltip: 'Edit food amounts',
              onPressed: _busy ? null : _beginEdit,
              icon: const Icon(Icons.edit_outlined),
            ),
          if (!_editing && !_meal.isDeleted)
            IconButton(
              key: const ValueKey('meal-detail-delete'),
              tooltip: 'Delete saved meal',
              onPressed: _busy ? null : _deleteMeal,
              icon: const Icon(Icons.delete_outline),
            ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 16, 20, 28),
        children: [
          const _DataLabel(label: 'SAVED MEAL'),
          const SizedBox(height: 8),
          Text(title, style: Theme.of(context).textTheme.headlineSmall),
          if (ingredients.isNotEmpty) ...[
            const SizedBox(height: 8),
            Center(
              child: SnFoodPlate(
                ingredients: {
                  for (final item in ingredients) item.foodId: item.massG,
                },
                size: 232,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              'Illustrative placement; measured masses and sources appear below.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
          if (_error != null) ...[
            const SizedBox(height: 12),
            _InlineMessage(message: _error!, isError: true),
          ],
          const SizedBox(height: 20),
          _Panel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const _DataLabel(label: 'MEASURED FOOD WEIGHT'),
                const SizedBox(height: 8),
                Text(
                  '${_displayNumber(_meal.netMassG)} g',
                  style: Theme.of(context).textTheme.headlineSmall,
                  key: const ValueKey('meal-measured-mass'),
                ),
                const SizedBox(height: 5),
                Text(
                  '${_displayNumber(_meal.unresolvedMassG)} g unassigned',
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          _Panel(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const _DataLabel(label: 'NUTRITION ESTIMATE'),
                const SizedBox(height: 8),
                Text(
                  _meal.nutritionComplete
                      ? 'Estimated from saved reference records'
                      : 'Nutrition estimate incomplete',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                if (_meal.nutritionComplete) ...[
                  const SizedBox(height: 10),
                  ...nutrients.map(
                    (entry) => Padding(
                      padding: const EdgeInsets.only(bottom: 5),
                      child: Text(
                        '${_nutrientLabel(entry.key)}: ${entry.value == null ? '—' : '${_displayNumber(entry.value!)} ${_nutrientUnit(entry.key)}'}',
                        style: Theme.of(context).textTheme.bodyLarge,
                      ),
                    ),
                  ),
                ] else ...[
                  const SizedBox(height: 5),
                  Text(
                    'One or more nutrition values are unavailable. A complete meal total is not shown.',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 22),
          const _DataLabel(label: 'FOOD ATTRIBUTION & SOURCES'),
          const SizedBox(height: 10),
          if (ingredients.isEmpty)
            const _InformationPanel(
              icon: Icons.restaurant_outlined,
              title: 'Ingredient details unavailable',
              body: 'The saved record does not include editable food attribution.',
            )
          else
            ...ingredients.map((ingredient) => _ingredientCard(ingredient)),
          if (_editing) ...[
            const SizedBox(height: 14),
            _Panel(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const _DataLabel(label: 'MASS CHECK'),
                  const SizedBox(height: 7),
                  Text(
                    _massSummary,
                    style: Theme.of(context).textTheme.bodyMedium,
                    key: const ValueKey('meal-edit-mass-summary'),
                  ),
                  if (_massValidationError case final message?) ...[
                    const SizedBox(height: 7),
                    Text(
                      message,
                      style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                        color: SnColors.warning,
                        fontWeight: FontWeight.w600,
                      ),
                      key: const ValueKey('meal-edit-mass-error'),
                    ),
                  ],
                  const SizedBox(height: 4),
                  Text(
                    'This correction keeps unassigned mass unchanged; attributed grams must stay within 0.5 g of their previous total.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          ],
          const SizedBox(height: 16),
          Text(
            'Total mass comes from the scale session. Food-level grams are attributed through the recorded session events; nutrition values are reference estimates.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      ),
      bottomNavigationBar: _editing
          ? SafeArea(
              top: false,
              child: Container(
                decoration: const BoxDecoration(
                  color: SnColors.canvas,
                  border: Border(top: BorderSide(color: SnColors.border)),
                ),
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 12),
                child: Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        key: const ValueKey('meal-edit-cancel'),
                        onPressed: _busy ? null : _cancelEdit,
                        child: const Text('Cancel'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: FilledButton(
                        key: const ValueKey('meal-edit-save'),
                        onPressed: _canSaveEdit ? _saveEdit : null,
                        child: _busy
                            ? const SizedBox(
                                width: 20,
                                height: 20,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Text('Save changes'),
                      ),
                    ),
                  ],
                ),
              ),
            )
          : null,
    );
  }

  String get _massSummary {
    final total = _editedMassTotal;
    if (total == null)
      return 'Enter each ingredient amount to check the total.';
    final unassigned = (_meal.netMassG - total).clamp(0, _meal.netMassG);
    return 'Attributed ${_displayNumber(total)} g + unassigned ${_displayNumber(unassigned)} g = measured ${_displayNumber(_meal.netMassG)} g.';
  }

  Widget _ingredientCard(MealIngredient ingredient) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: DecoratedBox(
      decoration: BoxDecoration(
        color: SnColors.subtle,
        borderRadius: BorderRadius.circular(SnRadius.card),
        border: Border.all(color: SnColors.border),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                SnFoodVector(foodId: ingredient.foodId, size: 44),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _foodLabel(ingredient.foodId),
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      if (foodIllustrationFor(ingredient.foodId) != null)
                        Text(
                          ingredient.foodId,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 9),
            if (_editing)
              TextField(
                key: ValueKey('meal-edit-amount-${ingredient.foodId}'),
                controller: _massControllers[ingredient.foodId],
                enabled: !_busy,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                inputFormatters: [
                  FilteringTextInputFormatter.allow(RegExp(r'[0-9.]')),
                ],
                decoration: InputDecoration(
                  labelText: 'Attributed grams',
                  suffixText: 'g',
                ),
              )
            else
              Text(
                'Attributed ${_displayNumber(ingredient.massG)} g',
                style: Theme.of(context).textTheme.bodyLarge,
              ),
            const SizedBox(height: 7),
            Text(
              'Source: ${ingredient.source ?? 'Unavailable'} · Record: ${ingredient.sourceRecordId ?? 'Unavailable'}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            if (ingredient.nutritionVersion != null) ...[
              const SizedBox(height: 4),
              Text(
                'Nutrition version: ${ingredient.nutritionVersion}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
            const SizedBox(height: 7),
            Text(
              _ingredientNutrients(ingredient),
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ],
        ),
      ),
    ),
  );

  String _ingredientNutrients(MealIngredient ingredient) {
    final entries =
        ingredient.nutrientsTotal.entries
            .where((entry) => entry.value != null)
            .toList()
          ..sort((left, right) => left.key.compareTo(right.key));
    if (entries.isEmpty) return 'Nutrition values unavailable.';
    return entries
        .map(
          (entry) =>
              '${_nutrientLabel(entry.key)} ${_displayNumber(entry.value!)} ${_nutrientUnit(entry.key)}',
        )
        .join(' · ');
  }
}

String _foodLabel(String foodId) => foodDisplayName(foodId);

String _nutrientLabel(String key) => key
    .split('_')
    .map(
      (part) =>
          part.isEmpty ? part : '${part[0].toUpperCase()}${part.substring(1)}',
    )
    .join(' ');

String _nutrientUnit(String key) => key == 'energy_kcal'
    ? 'kcal'
    : key.endsWith('_mg')
    ? 'mg'
    : 'g';

class ConnectedProfileScreen extends StatelessWidget {
  const ConnectedProfileScreen({
    required this.api,
    required this.user,
    required this.reloadKey,
    required this.onLogout,
    required this.onUpdated,
    super.key,
  });

  final SmartNutriApi api;
  final ApiUser user;
  final int reloadKey;
  final Future<void> Function() onLogout;
  final VoidCallback onUpdated;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(22, 26, 22, 28),
      children: [
        const _PageTitle(
          eyebrow: 'ACCOUNT & DEVICES',
          title: 'Your system.',
          description: 'Connection states are reported by the local service.',
        ),
        const SizedBox(height: 18),
        _Panel(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const _DataLabel(label: 'SIGNED IN'),
              const SizedBox(height: 6),
              if (user.displayName != null && user.displayName!.isNotEmpty) ...[
                Text(
                  user.displayName!,
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 2),
              ],
              Text(
                user.email,
                style: user.displayName == null
                    ? Theme.of(context).textTheme.titleLarge
                    : Theme.of(context).textTheme.bodyMedium,
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        _ReloadFutureBuilder<List<Object>>(
          load: () =>
              Future.wait<Object>([api.health(), api.devices(), api.goals()]),
          reloadKey: reloadKey,
          builder: (context, snapshot, retry) {
            if (snapshot.hasError) return _LoadError(onRetry: retry);
            if (!snapshot.hasData)
              return const _LoadingPanel(label: 'Checking local devices…');
            final health = snapshot.data![0] as ServiceHealth;
            final devices = snapshot.data![1] as List<DeviceState>;
            final goals = snapshot.data![2] as GoalSettings;
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _Panel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const ScaleModelPreview(size: 190),
                      const SizedBox(height: 8),
                      Text(
                        'Local hardware',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 12),
                      _StateLine(label: 'API', state: health.api),
                      _StateLine(label: 'Camera', state: health.camera),
                      _StateLine(label: 'Scale', state: health.scale),
                      _StateLine(label: 'Model', state: health.detector),
                      const SizedBox(height: 8),
                      Text(
                        devices.isEmpty
                            ? 'No device is registered to this account.'
                            : devices
                                  .map(
                                    (item) => '${item.deviceId}: ${item.state}',
                                  )
                                  .join('\n'),
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                _GoalsForm(api: api, goals: goals, onUpdated: onUpdated),
              ],
            );
          },
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          key: const ValueKey('connected-logout'),
          onPressed: onLogout,
          icon: const Icon(Icons.logout_rounded),
          label: const Text('Sign out'),
        ),
      ],
    );
  }
}

class _GoalsForm extends StatefulWidget {
  const _GoalsForm({
    required this.api,
    required this.goals,
    required this.onUpdated,
  });

  final SmartNutriApi api;
  final GoalSettings goals;
  final VoidCallback onUpdated;

  @override
  State<_GoalsForm> createState() => _GoalsFormState();
}

class _GoalsFormState extends State<_GoalsForm> {
  late final TextEditingController _energyController;
  late final TextEditingController _proteinController;
  late final TextEditingController _carbohydrateController;
  late final TextEditingController _fatController;
  bool _busy = false;
  String? _message;

  @override
  void initState() {
    super.initState();
    _energyController = TextEditingController(
      text: _goalText(widget.goals.energyKcal),
    );
    _proteinController = TextEditingController(
      text: _goalText(widget.goals.proteinG),
    );
    _carbohydrateController = TextEditingController(
      text: _goalText(widget.goals.carbohydrateG),
    );
    _fatController = TextEditingController(text: _goalText(widget.goals.fatG));
  }

  Future<void> _save() async {
    double? parse(TextEditingController controller) {
      final text = controller.text.trim();
      if (text.isEmpty) return null;
      final value = double.tryParse(text);
      if (value == null || value < 0 || !value.isFinite)
        throw const FormatException();
      return value;
    }

    try {
      final values = GoalUpdate(
        timezoneName: widget.goals.timezoneName,
        energyKcal: parse(_energyController),
        proteinG: parse(_proteinController),
        carbohydrateG: parse(_carbohydrateController),
        fatG: parse(_fatController),
        fiberG: widget.goals.fiberG,
        sodiumMg: widget.goals.sodiumMg,
      );
      setState(() {
        _busy = true;
        _message = null;
      });
      await widget.api.updateGoals(values);
      widget.onUpdated();
      if (mounted) setState(() => _message = 'Goals saved by the service.');
    } on FormatException {
      setState(
        () => _message = 'Enter a nonnegative number or leave the field empty.',
      );
    } on ApiClientException catch (error) {
      if (mounted) setState(() => _message = error.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  void dispose() {
    _energyController.dispose();
    _proteinController.dispose();
    _carbohydrateController.dispose();
    _fatController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return _Panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Daily targets', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 4),
          Text(
            'Targets are optional. Leave any field empty to keep that target unset; values are personal tracking goals, not nutrition advice.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: 12),
          TextField(
            key: const ValueKey('goal-energy'),
            controller: _energyController,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Energy · kcal'),
          ),
          const SizedBox(height: 10),
          TextField(
            key: const ValueKey('goal-protein'),
            controller: _proteinController,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Protein · g'),
          ),
          const SizedBox(height: 10),
          TextField(
            key: const ValueKey('goal-carbohydrate'),
            controller: _carbohydrateController,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Carbohydrates · g'),
          ),
          const SizedBox(height: 10),
          TextField(
            key: const ValueKey('goal-fat'),
            controller: _fatController,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(labelText: 'Fat · g'),
          ),
          if (_message != null) ...[
            const SizedBox(height: 8),
            Text(_message!, style: Theme.of(context).textTheme.bodyMedium),
          ],
          const SizedBox(height: 12),
          FilledButton(
            key: const ValueKey('save-goals'),
            onPressed: _busy ? null : _save,
            child: Text(_busy ? 'Saving…' : 'Save targets'),
          ),
        ],
      ),
    );
  }
}

class _BrandMark extends StatelessWidget {
  const _BrandMark();

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        const SnPlateMark(size: 32),
        const SizedBox(width: 12),
        Text(
          'SMARTNUTRI',
          style: Theme.of(context).textTheme.titleMedium
              ?.copyWith(letterSpacing: 1.2),
        ),
      ],
    );
  }
}

class _PageTitle extends StatelessWidget {
  const _PageTitle({
    required this.eyebrow,
    required this.title,
    required this.description,
  });

  final String eyebrow;
  final String title;
  final String description;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Text(
        eyebrow,
        style: Theme.of(context).textTheme.labelLarge
            ?.copyWith(color: SnColors.pressed, letterSpacing: 1),
      ),
      const SizedBox(height: 7),
      Text(title, style: Theme.of(context).textTheme.displaySmall),
      const SizedBox(height: 7),
      Text(description, style: Theme.of(context).textTheme.bodyMedium),
    ],
  );
}

class _Panel extends StatelessWidget {
  const _Panel({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(18),
    decoration: BoxDecoration(
      color: SnColors.canvas,
      borderRadius: BorderRadius.circular(SnRadius.card),
      border: Border.all(color: SnColors.border),
    ),
    child: child,
  );
}

class _InformationPanel extends StatelessWidget {
  const _InformationPanel({
    required this.icon,
    required this.title,
    required this.body,
  });

  final IconData icon;
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, color: SnColors.pressed),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 5),
              Text(body, style: Theme.of(context).textTheme.bodyMedium),
            ],
          ),
        ),
      ],
    ),
  );
}

class _LoadingPanel extends StatelessWidget {
  const _LoadingPanel({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Row(
      children: [
        const SizedBox.square(
          dimension: 20,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Text(label, style: Theme.of(context).textTheme.bodyMedium),
        ),
      ],
    ),
  );
}

class _ReloadFutureBuilder<T> extends StatefulWidget {
  const _ReloadFutureBuilder({
    required this.load,
    required this.builder,
    this.reloadKey,
    super.key,
  });

  final Future<T> Function() load;
  final Object? reloadKey;
  final Widget Function(
    BuildContext context,
    AsyncSnapshot<T> snapshot,
    VoidCallback retry,
  )
  builder;

  @override
  State<_ReloadFutureBuilder<T>> createState() =>
      _ReloadFutureBuilderState<T>();
}

class _ReloadFutureBuilderState<T> extends State<_ReloadFutureBuilder<T>> {
  late Future<T> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.load();
  }

  @override
  void didUpdateWidget(covariant _ReloadFutureBuilder<T> oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.reloadKey != widget.reloadKey) _future = widget.load();
  }

  void _retry() => setState(() => _future = widget.load());

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
    future: _future,
    builder: (context, snapshot) => widget.builder(context, snapshot, _retry),
  );
}

class _LoadError extends StatelessWidget {
  const _LoadError({required this.onRetry});

  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      const _InformationPanel(
        icon: Icons.cloud_off_outlined,
        title: 'Service unavailable',
        body: 'Could not load this account data. Check the local service connection and try again.',
      ),
      const SizedBox(height: 8),
      OutlinedButton(onPressed: onRetry, child: const Text('Retry')),
    ],
  );
}

class _InlineMessage extends StatelessWidget {
  const _InlineMessage({required this.message, required this.isError});

  final String message;
  final bool isError;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(13),
    decoration: BoxDecoration(
      color: isError ? SnColors.faint : SnColors.soft,
      borderRadius: BorderRadius.circular(SnRadius.field),
      border: Border.all(color: SnColors.border),
    ),
    child: Text(
      message,
      style: Theme.of(context).textTheme.bodyMedium
          ?.copyWith(color: isError ? SnColors.error : SnColors.pressed),
    ),
  );
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _DataLabel(label: label),
        const SizedBox(height: 7),
        Text(value, style: Theme.of(context).textTheme.titleLarge),
      ],
    ),
  );
}

class _DataLabel extends StatelessWidget {
  const _DataLabel({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) => Text(
    label,
    style: Theme.of(context).textTheme.labelSmall?.copyWith(
      color: SnColors.muted,
      letterSpacing: 0.8,
      fontWeight: FontWeight.w700,
    ),
  );
}

class _Pill extends StatelessWidget {
  const _Pill({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
    decoration: BoxDecoration(
      color: SnColors.soft,
      borderRadius: BorderRadius.circular(SnRadius.pill),
    ),
    child: Text(
      label,
      style: const TextStyle(
        fontSize: 9,
        fontWeight: FontWeight.w800,
        color: SnColors.pressed,
      ),
    ),
  );
}

class _StateLine extends StatelessWidget {
  const _StateLine({required this.label, required this.state});

  final String label;
  final String state;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      children: [
        Expanded(
          child: Text(label, style: Theme.of(context).textTheme.titleMedium),
        ),
        Text(
          state.replaceAll('_', ' '),
          style: Theme.of(context).textTheme.bodyMedium,
        ),
      ],
    ),
  );
}

String _goalText(Object? value) => value == null ? '' : _displayNumber(value);

String _displayNumber(Object? value) {
  final number = _asDouble(value);
  if (number == number.roundToDouble()) return number.toInt().toString();
  return number.toStringAsFixed(1);
}

double _asDouble(Object? value) {
  if (value is num) return value.toDouble();
  if (value is String) return double.tryParse(value) ?? 0;
  return 0;
}
