import 'dart:async';
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api_client.dart';
import 'api_models.dart';
import 'design_tokens.dart';
import 'food_illustrations.dart';
import 'live_scan_controls.dart';
import 'sn_artwork.dart';
import 'sn_bottom_nav.dart';
import 'sn_components.dart';
import 'sn_plate_mark.dart';

part 'scan_nutrition.dart';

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
        semanticLabel: '3D preview of the Smart Nutrition scale assembly',
      ),
    ),
  );
}

class SmartNutriLanding extends StatefulWidget {
  const SmartNutriLanding({
    required this.api,
    this.buildFixturePreview,
    this.defaultEndpoint = '',
    super.key,
  });

  final SmartNutriApi api;
  final Widget Function(VoidCallback onExit)? buildFixturePreview;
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
    _endpointController = TextEditingController(
      text: widget.defaultEndpoint.isEmpty
          ? 'http://127.0.0.1:8000'
          : widget.defaultEndpoint,
    );
    _restore();
  }

  Future<void> _restore() async {
    try {
      if (widget.defaultEndpoint.isNotEmpty) {
        await widget.api.configureEndpoint(widget.defaultEndpoint);
      }
      final user = await widget.api.restoreSession();
      if (!mounted) return;
      if (widget.defaultEndpoint.isEmpty && widget.api.endpoint != null) {
        _endpointController.text = widget.api.endpoint!;
      }
      if (user != null) setState(() => _user = user);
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
    var updatingLanDemo = false;
    String? status;
    var failed = false;
    final lanClient = widget.api is SmartNutriApiClient
        ? widget.api as SmartNutriApiClient
        : null;
    if (lanClient != null) {
      await lanClient.loadLanDemoHttpEnabled();
    }
    if (!mounted) return;
    var lanDemoEnabled = lanClient?.lanDemoHttpEnabled ?? false;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          title: const Text('Connect to your local service'),
          content: SizedBox(
            width: 420,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const SnConnectDiagram(height: 64),
                  const SizedBox(height: SnSpace.md),
                  TextField(
                    key: const ValueKey('service-endpoint'),
                    controller: _endpointController,
                    keyboardType: TextInputType.url,
                    autocorrect: false,
                    decoration: InputDecoration(
                      labelText: 'Service URL',
                      hintText: lanDemoEnabled
                          ? 'http://192.168.1.20:8000'
                          : 'https://your-local-service:8000',
                    ),
                  ),
                  if (lanClient?.lanDemoAvailable ?? false) ...[
                    const SizedBox(height: SnSpace.xs),
                    SwitchListTile.adaptive(
                      key: const ValueKey('lan-demo-http-toggle'),
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Private LAN demo (HTTP)'),
                      subtitle: const Text(
                        'Debug build only. Use a private laptop address on the same Wi-Fi.',
                      ),
                      value: lanDemoEnabled,
                      onChanged: (testing || updatingLanDemo)
                          ? null
                          : (value) async {
                              setDialogState(() {
                                updatingLanDemo = true;
                                status = null;
                                failed = false;
                              });
                              try {
                                await lanClient!.setLanDemoHttpEnabled(value);
                                if (!dialogContext.mounted) return;
                                setDialogState(() {
                                  lanDemoEnabled =
                                      lanClient.lanDemoHttpEnabled;
                                  status = null;
                                  failed = false;
                                });
                              } on ApiClientException catch (error) {
                                if (!dialogContext.mounted) return;
                                setDialogState(() {
                                  lanDemoEnabled =
                                      lanClient!.lanDemoHttpEnabled;
                                  status = error.message;
                                  failed = true;
                                });
                              } catch (_) {
                                if (!dialogContext.mounted) return;
                                setDialogState(() {
                                  lanDemoEnabled =
                                      lanClient!.lanDemoHttpEnabled;
                                  status =
                                      'Secure token storage is unavailable on this device.';
                                  failed = true;
                                });
                              } finally {
                                if (dialogContext.mounted) {
                                  setDialogState(() => updatingLanDemo = false);
                                }
                              }
                            },
                    ),
                  ],
                  const SizedBox(height: SnSpace.sm),
                  Text(
                    lanDemoEnabled
                        ? 'The local demo accepts only private IPv4 or .local addresses. Release builds still require HTTPS.'
                        : 'Use HTTPS. Localhost remains the default outside LAN demo mode.',
                    style: Theme.of(dialogContext).textTheme.bodySmall,
                  ),
                  if (status != null) ...[
                    const SizedBox(height: SnSpace.md),
                    _InlineMessage(message: status!, isError: failed),
                  ],
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: (testing || updatingLanDemo)
                  ? null
                  : () => Navigator.of(dialogContext).pop(),
              child: const Text('Close'),
            ),
            FilledButton.icon(
              key: const ValueKey('test-service-connection'),
              style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
              onPressed: (testing || updatingLanDemo)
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
                        final scaleState = switch (health.scale) {
                          'ready' => 'Scale ready',
                          'calibration_required' =>
                            'Scale calibration required',
                          'offline' => 'Scale offline',
                          'not_configured' ||
                          'configured' => 'Scale not configured',
                          _ => 'Scale status unavailable',
                        };
                        setDialogState(() {
                          status =
                              'Connected to the $mode. $scaleState. Camera: ${health.camera}; detector: ${health.detector}.';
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
    final previewBuilder = widget.buildFixturePreview;
    if (_fixturePreview && previewBuilder != null) {
      return previewBuilder(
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
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return AnimatedSwitcher(
      duration: reduceMotion ? Duration.zero : SnDuration.screen,
      switchInCurve: SnCurve.ease,
      switchOutCurve: SnCurve.ease,
      child: KeyedSubtree(
        key: ValueKey(_page),
        child: switch (_page) {
          _LandingPage.welcome => _buildWelcome(),
          _LandingPage.signIn => _buildSignIn(),
          _LandingPage.createAccount => _buildCreateAccount(),
        },
      ),
    );
  }

  Widget _buildWelcome() => Scaffold(
    body: SnEditorialBackdrop(
      variant: SnBackdropVariant.welcome,
      child: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 540),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(
                SnSpace.page,
                SnSpace.xl,
                SnSpace.page,
                SnSpace.xxl,
              ),
              children: [
                const _BrandMark(),
                const SizedBox(height: SnSpace.lg),
                SnResultReveal(
                  child: SnCard(
                    color: SnColors.warm,
                    radius: SnRadius.hero,
                    padding: const EdgeInsets.fromLTRB(
                      SnSpace.page,
                      SnSpace.xl,
                      SnSpace.page,
                      SnSpace.xl,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.center,
                      children: [
                        const SnWelcomeIllustration(size: 192),
                        const SizedBox(height: SnSpace.lg),
                        Text(
                          'Your plate, understood.',
                          textAlign: TextAlign.center,
                          style: Theme.of(context).textTheme.displaySmall,
                        ),
                        const SizedBox(height: SnSpace.sm),
                        Text(
                          'Measured weights. Clear nutrition.',
                          textAlign: TextAlign.center,
                          style: Theme.of(context).textTheme.bodyLarge
                              ?.copyWith(color: SnColors.secondary),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: SnSpace.xl),
                SnPressScale(
                  child: FilledButton(
                    key: const ValueKey('welcome-get-started'),
                    onPressed: () => setState(() {
                      _page = _LandingPage.createAccount;
                      _message = null;
                    }),
                    child: const Text('Get started'),
                  ),
                ),
                const SizedBox(height: SnSpace.sm),
                SnPressScale(
                  child: OutlinedButton(
                    key: const ValueKey('welcome-sign-in'),
                    onPressed: () => setState(() {
                      _page = _LandingPage.signIn;
                      _message = null;
                    }),
                    child: const Text('Sign in'),
                  ),
                ),
                const SizedBox(height: SnSpace.md),
                Row(
                  children: [
                    Expanded(
                      child: TextButton.icon(
                        key: const ValueKey('welcome-connection-settings'),
                        onPressed: _openConnectionSettings,
                        icon: const Icon(
                          Icons.settings_ethernet_rounded,
                          size: 18,
                        ),
                        label: const Text('Connection settings'),
                      ),
                    ),
                  ],
                ),
                if (_message != null) ...[
                  const SizedBox(height: SnSpace.sm),
                  _InlineMessage(message: _message!, isError: _isError),
                ],
                if (widget.buildFixturePreview != null) ...[
                  const SizedBox(height: SnSpace.md),
                  const Divider(height: 1, color: SnColors.border),
                  const SizedBox(height: SnSpace.md),
                  const Wrap(
                    alignment: WrapAlignment.spaceBetween,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    spacing: SnSpace.sm,
                    runSpacing: SnSpace.xs,
                    children: [
                      _DataLabel(label: 'ISOLATED SANDBOX'),
                      SnDemoBadge(label: 'NO HARDWARE'),
                    ],
                  ),
                  const SizedBox(height: SnSpace.sm),
                  OutlinedButton.icon(
                    key: const ValueKey('open-fixture-preview'),
                    onPressed: _busy
                        ? null
                        : () => setState(() => _fixturePreview = true),
                    icon: const Icon(Icons.science_outlined, size: 18),
                    label: const Text('Open isolated fixture preview'),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    ),
  );

  Widget _buildSignIn() => _accountPage(
    title: 'Welcome back.',
    description: 'Sign in to your local account.',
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
            const SizedBox(height: SnSpace.lg),
            SnPressScale(
              child: FilledButton(
                key: const ValueKey('sign-in'),
                onPressed: _busy ? null : _signIn,
                child: Text(_busy ? 'Connecting…' : 'Sign in'),
              ),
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
        child: const Text('New to Smart Nutrition? Create account'),
      ),
    ],
  );

  Widget _buildCreateAccount() => _accountPage(
    title: 'Create your account',
    description: 'Account and meal history stay local.',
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
            const SizedBox(height: SnSpace.lg),
            SnPressScale(
              child: FilledButton(
                key: const ValueKey('create-account-submit'),
                onPressed: _busy ? null : _register,
                child: Text(_busy ? 'Creating account…' : 'Create account'),
              ),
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
    body: SnEditorialBackdrop(
      variant: SnBackdropVariant.auth,
      child: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 540),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(
                SnSpace.page,
                SnSpace.lg,
                SnSpace.page,
                SnSpace.xxl,
              ),
              children: [
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    key: const ValueKey('back-to-welcome'),
                    onPressed: () => setState(() {
                      _page = _LandingPage.welcome;
                      _message = null;
                    }),
                    icon: const Icon(Icons.arrow_back_rounded, size: 18),
                    label: const Text('Back'),
                  ),
                ),
                const SizedBox(height: SnSpace.sm),
                const Row(
                  children: [
                    SnAuthHeaderArt(size: 52),
                    SizedBox(width: SnSpace.md),
                    Expanded(child: _BrandMark(showIcon: false)),
                  ],
                ),
                const SizedBox(height: SnSpace.lg),
                Text(title, style: Theme.of(context).textTheme.headlineSmall),
                const SizedBox(height: SnSpace.xs),
                Text(
                  description,
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                const SizedBox(height: SnSpace.lg),
                SnCard(
                  padding: const EdgeInsets.all(SnSpace.page),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: children,
                  ),
                ),
                if (_message != null) ...[
                  const SizedBox(height: SnSpace.md),
                  _InlineMessage(message: _message!, isError: _isError),
                ],
              ],
            ),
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
        displayName: widget.user.displayName,
        onOpenDiary: () => _selectTab(2),
      ),
      ConnectedScanScreen(
        api: widget.api,
        onSaved: _refresh,
        visible: _selectedTab == 1,
      ),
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
        child: SnTabTransition(
          index: _selectedTab,
          child: IndexedStack(index: _selectedTab, children: retainedPages),
        ),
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
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    Navigator.of(context).push<void>(
      _snPageRoute(
        builder: (_) => ConnectedTrendsScreen(api: widget.api),
        reduceMotion: reduceMotion,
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
    this.displayName,
    this.onOpenDiary,
    super.key,
  });

  final SmartNutriApi api;
  final int reloadKey;
  final VoidCallback onOpenScan;
  final VoidCallback onOpenTrends;
  final String? displayName;
  final VoidCallback? onOpenDiary;

  @override
  Widget build(BuildContext context) {
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.today,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: ListView(
            key: ValueKey('connected-today-$reloadKey'),
            padding: const EdgeInsets.fromLTRB(
              SnSpace.page,
              SnSpace.lg,
              SnSpace.page,
              SnSpace.xxl,
            ),
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      displayName?.trim().isNotEmpty == true
                          ? 'Hi, ${displayName!.trim().split(RegExp(r"\s+")).first}'
                          : 'Today',
                      key: const ValueKey('connected-today-heading'),
                      style: Theme.of(context).textTheme.displaySmall,
                    ),
                  ),
                  TextButton.icon(
                    key: const ValueKey('connected-today-open-trends'),
                    onPressed: onOpenTrends,
                    icon: const Icon(Icons.insights_outlined, size: 18),
                    label: const Text('This week'),
                  ),
                ],
              ),
              Text(
                'Your nutrition today',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const SizedBox(height: SnSpace.md),
              _ReloadFutureBuilder<(DailySummary, GoalSettings)>(
                load: () async => (await api.dailySummary(), await api.goals()),
                reloadKey: reloadKey,
                builder: (context, snapshot, retry) {
                  if (snapshot.hasError) return _LoadError(onRetry: retry);
                  if (!snapshot.hasData) {
                    return const _LoadingPanel(
                      label: 'Loading today’s saved meals…',
                    );
                  }
                  final (daily, goals) = snapshot.data!;
                  final energy = daily.energyKcal;
                  final target = goals.energyKcal;
                  final nutritionReady =
                      daily.mealCount > 0 && daily.nutritionComplete;
                  final hasEnergyTarget = target != null && target > 0;
                  final canShowProgress =
                      nutritionReady && energy != null && hasEnergyTarget;
                  final progress = canShowProgress
                      ? (energy / target).clamp(0.0, 1.0)
                      : 0.0;

                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      SnResultReveal(
                        child: SnCard(
                          color: SnColors.warm,
                          radius: SnRadius.hero,
                          padding: EdgeInsets.zero,
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(SnRadius.hero),
                            child: Stack(
                              children: [
                                const Positioned.fill(child: SnTodayTableArt()),
                                Padding(
                                  padding: const EdgeInsets.all(SnSpace.lg),
                                  child: Row(
                                    children: [
                                      SnPlateRing(
                                        progress: progress,
                                        hasTarget: hasEnergyTarget,
                                        size: 96,
                                        center: canShowProgress
                                            ? Column(
                                                mainAxisSize: MainAxisSize.min,
                                                children: [
                                                  Text(
                                                    '${(energy / target * 100).round()}%',
                                                    style: Theme.of(context)
                                                        .textTheme
                                                        .titleMedium
                                                        ?.copyWith(
                                                          fontFeatures:
                                                              SnText.tabular,
                                                          fontWeight:
                                                              FontWeight.w800,
                                                        ),
                                                  ),
                                                  const Text(
                                                    'of goal',
                                                    style: TextStyle(
                                                      color: SnColors.muted,
                                                      fontSize: 10,
                                                      fontWeight:
                                                          FontWeight.w600,
                                                    ),
                                                  ),
                                                ],
                                              )
                                            : null,
                                      ),
                                      const SizedBox(width: SnSpace.lg),
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            const _DataLabel(
                                              label: 'Energy today',
                                            ),
                                            const SizedBox(height: SnSpace.xs),
                                            Text(
                                              nutritionReady && energy != null
                                                  ? '${_displayNumber(energy)} kcal'
                                                  : '—',
                                              style: SnText.metric(context),
                                            ),
                                            const SizedBox(height: SnSpace.xs),
                                            Text(
                                              target == null
                                                  ? 'No target set'
                                                  : 'Target: ${_displayNumber(target)} kcal',
                                              style: Theme.of(context)
                                                  .textTheme
                                                  .bodyMedium,
                                            ),
                                            if (daily.mealCount > 0 &&
                                                (!daily.nutritionComplete ||
                                                    energy == null ||
                                                    hasEnergyTarget)) ...[
                                              const SizedBox(
                                                height: SnSpace.xs,
                                              ),
                                              Text(
                                                !daily.nutritionComplete
                                                    ? 'A complete energy total is unavailable.'
                                                    : energy == null
                                                    ? 'Energy is unavailable for today.'
                                                    : target == null ||
                                                          target <= 0
                                                    ? 'Set a positive target to see progress.'
                                                    : _energyRemaining(
                                                        energy,
                                                        target,
                                                      ),
                                                style: Theme.of(context)
                                                    .textTheme
                                                    .bodySmall,
                                              ),
                                            ],
                                          ],
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: SnSpace.md),
                      Row(
                        children: [
                          Expanded(
                            child: _MetricCard(
                              label: 'Meals',
                              value: '${daily.mealCount}',
                            ),
                          ),
                          const SizedBox(width: SnSpace.md),
                          Expanded(
                            child: _MetricCard(
                              label: 'Mass logged',
                              value: daily.mealCount == 0
                                  ? '—'
                                  : '${_displayNumber(daily.netMassG)} g',
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: SnSpace.md),
                      if (nutritionReady)
                        _MacroSummary(daily: daily, goals: goals)
                      else if (daily.mealCount == 0)
                        SnResultReveal(
                          child: SnCard(
                            color: SnColors.warm,
                            radius: SnRadius.hero,
                            padding: const EdgeInsets.all(SnSpace.lg),
                            child: Column(
                              children: [
                                const SnTodayJournalArt(height: 104),
                                const SizedBox(height: SnSpace.sm),
                                Text(
                                  'No meals today',
                                  style: Theme.of(context).textTheme.titleSmall,
                                ),
                              ],
                            ),
                          ),
                        )
                      else
                        const SnStateBlock(
                          icon: Icons.info_outline_rounded,
                          tone: SnTone.warning,
                          title: 'Incomplete nutrition',
                          body: 'Some nutrition values are unknown. Complete totals remain hidden.',
                        ),
                      const SizedBox(height: SnSpace.md),
                      SnPressScale(
                        child: FilledButton.icon(
                          key: const ValueKey('connected-today-open-scan'),
                          onPressed: onOpenScan,
                          icon: const Icon(Icons.center_focus_strong_rounded),
                          label: const Text('Open Scan'),
                        ),
                      ),
                      if (daily.mealCount > 0 && onOpenDiary != null)
                        _ReloadFutureBuilder<List<SavedMeal>>(
                          load: () => api.history(limit: 1),
                          reloadKey: reloadKey,
                          builder: (context, history, _) {
                            final meals = history.data;
                            if (meals == null || meals.isEmpty)
                              return const SizedBox.shrink();
                            final meal = meals.first;
                            return Padding(
                              padding: const EdgeInsets.only(top: SnSpace.md),
                              child: SnCard(
                                padding: EdgeInsets.zero,
                                child: Material(
                                  color: Colors.transparent,
                                  borderRadius: BorderRadius.circular(20),
                                  clipBehavior: Clip.antiAlias,
                                  child: ListTile(
                                    leading: SnFoodPlate(
                                      size: 52,
                                      ingredients: {
                                        for (final entry
                                            in meal.ingredients.entries)
                                          entry.key: entry.value.massG,
                                      },
                                    ),
                                    title: const Text('Latest meal'),
                                    subtitle: Text(
                                      meal.ingredients.keys
                                          .map(
                                            (id) =>
                                                foodIllustrationFor(id)
                                                    ?.displayName ??
                                                foodDisplayName(id),
                                          )
                                          .join(' \u00B7 '),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                    trailing: const Icon(
                                      Icons.chevron_right_rounded,
                                    ),
                                    onTap: onOpenDiary,
                                  ),
                                ),
                              ),
                            );
                          },
                        ),
                    ],
                  );
                },
              ),
            ],
          ),
        ),
      ),
    );
  }
}

String _scanStatusLabel(String status) => switch (status) {
  'awaiting_tare' => 'Tare needed',
  'ready' => 'Ready',
  'review_required' => 'Needs review',
  'meal_updated' => 'Updated',
  'saved' => 'Saved',
  'closed' => 'Closed',
  'error' => 'Unavailable',
  _ => 'In progress',
};

String _energyRemaining(double energy, double target) {
  final difference = target - energy;
  if (difference >= 0) {
    return '${_displayNumber(difference)} kcal to personal target';
  }
  return '${_displayNumber(difference.abs())} kcal above personal target';
}

class _MacroSummary extends StatelessWidget {
  const _MacroSummary({required this.daily, required this.goals});

  final DailySummary daily;
  final GoalSettings goals;

  @override
  Widget build(BuildContext context) {
    String value(String key) {
      final amount = daily.nutrientTotals[key];
      return amount == null ? '—' : '${_displayNumber(amount)} g';
    }

    return Row(
      children: [
        Expanded(
          child: SnMacroTile(
            label: 'Protein',
            valueText: value('protein_g'),
            accentColor: SnColors.protein,
            currentValue: daily.nutrientTotals['protein_g'],
            targetValue: goals.proteinG,
            compact: true,
          ),
        ),
        const SizedBox(width: SnSpace.sm),
        Expanded(
          child: SnMacroTile(
            label: 'Carbs',
            valueText: value('carbohydrate_g'),
            accentColor: SnColors.carbs,
            currentValue: daily.nutrientTotals['carbohydrate_g'],
            targetValue: goals.carbohydrateG,
            compact: true,
          ),
        ),
        const SizedBox(width: SnSpace.sm),
        Expanded(
          child: SnMacroTile(
            label: 'Fat',
            valueText: value('fat_g'),
            accentColor: SnColors.fat,
            currentValue: daily.nutrientTotals['fat_g'],
            targetValue: goals.fatG,
            compact: true,
          ),
        ),
      ],
    );
  }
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
    body: SnEditorialBackdrop(
      variant: SnBackdropVariant.trends,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: FutureBuilder<(List<DailySummary>, GoalSettings)>(
            future: _week,
            builder: (context, snapshot) {
              if (snapshot.hasError) return _LoadError(onRetry: _reload);
              if (!snapshot.hasData)
                return const _LoadingPanel(label: 'Loading saved days…');
              final (days, goals) = snapshot.data!;
              final target = _target(goals);
              final values = days.map(_completeValue).toList(growable: false);
              final observed = values.whereType<double>().toList(
                growable: false,
              );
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
                padding: const EdgeInsets.fromLTRB(
                  SnSpace.page,
                  SnSpace.lg,
                  SnSpace.page,
                  SnSpace.xxl,
                ),
                children: [
                  const SizedBox(height: SnSpace.md),
                  Wrap(
                    spacing: SnSpace.sm,
                    runSpacing: SnSpace.sm,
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
                  const SizedBox(height: SnSpace.md),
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
                        const SizedBox(height: SnSpace.xs),
                        Text(
                          'Only complete saved days are charted.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        const SizedBox(height: SnSpace.lg),
                        SizedBox(
                          height: 176,
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: List.generate(days.length, (index) {
                              final day = days[index];
                              final value = values[index];
                              final ratio = value == null
                                  ? 0.0
                                  : (value / scaleMaximum)
                                        .clamp(0, 1)
                                        .toDouble();
                              return Expanded(
                                child: Padding(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 3,
                                  ),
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
                                          child: AnimatedFractionallySizedBox(
                                            duration:
                                                (MediaQuery.maybeDisableAnimationsOf(
                                                      context,
                                                    ) ??
                                                    false)
                                                ? Duration.zero
                                                : SnDuration.ring,
                                            curve: SnCurve.ring,
                                            heightFactor: ratio,
                                            widthFactor: 0.68,
                                            alignment: Alignment.bottomCenter,
                                            child: DecoratedBox(
                                              decoration: BoxDecoration(
                                                color: SnColors.primary,
                                                borderRadius:
                                                    BorderRadius.circular(10),
                                              ),
                                            ),
                                          ),
                                        ),
                                      ),
                                      const SizedBox(height: 8),
                                      Text(
                                        _weekday(day.localDay),
                                        style: Theme.of(context)
                                            .textTheme
                                            .bodySmall,
                                      ),
                                    ],
                                  ),
                                ),
                              );
                            }),
                          ),
                        ),
                        if (days.every((day) => day.mealCount == 0)) ...[
                          const SizedBox(height: SnSpace.lg),
                          Column(
                            children: [
                              const SnEmptyPlateArt(size: 64),
                              const SizedBox(height: SnSpace.sm),
                              Text(
                                'No saved meals this week',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              const SizedBox(height: SnSpace.xs),
                              Text(
                                'Daily totals appear here after meals are saved.',
                                textAlign: TextAlign.center,
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            ],
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ),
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
    this.visible = true,
    super.key,
  });

  final bool visible;
  final SmartNutriApi api;
  final VoidCallback onSaved;

  @override
  State<ConnectedScanScreen> createState() => _ConnectedScanScreenState();
}

class _ConnectedScanScreenState extends State<ConnectedScanScreen>
    with WidgetsBindingObserver {
  Timer? _poll;
  String _phase = 'idle';
  String? _armed;
  int _generation = 0;
  bool _commandBusy = false;

  void _pause() {
    _poll?.cancel();
    _generation++;
    final id = _armed;
    _armed = null;
    _phase = 'idle';
    _commandBusy = false;
    if (id != null) unawaited(_stopQuietly(widget.api, id));
  }

  Future<void> _stopQuietly(SmartNutriApi api, String id) async {
    try {
      await api.liveScan('stop', sessionId: id);
    } catch (_) {
      /* The server lease expires without polling. */
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed && mounted) setState(_pause);
  }

  Future<void> _discardScan(MealSessionSnapshot current) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Discard this scan?'),
        content: const Text('Unsaved foods will be removed.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Keep'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Discard'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    _pause();
    try {
      await widget.api.discardScan(current);
      if (!mounted) return;
      unawaited(_sessionSubscription?.cancel());
      setState(() {
        _watchingSessionId = null;
        _liveSession = null;
        _clearLiveWeight(resetSequence: true);
        _sessionReloadGeneration++;
        _fixtureActionError = null;
      });
    } catch (_) {
      if (mounted)
        setState(() {
          _sessionReloadGeneration++;
          _fixtureActionError = 'Check the latest scan before retrying.';
        });
    }
  }

  Future<void> _command(String action, [String? id]) async {
    if (!widget.visible || (_commandBusy && action != 'stop')) return;
    _poll?.cancel();
    final generation = ++_generation;
    final api = widget.api;
    if (action != 'poll')
      setState(() {
        _commandBusy = true;
        _fixtureActionError = null;
      });
    try {
      final result = await api.liveScan(action, sessionId: id);
      if (!mounted || generation != _generation) {
        if (action == 'tare_empty' || action == 'resume')
          await _stopQuietly(api, result.session.sessionId);
        return;
      }
      final updated = result.session;
      if (_watchingSessionId != updated.sessionId)
        _watchSession(updated.sessionId, updated.revision);
      setState(() {
        _phase = action == 'stop' ? 'idle' : result.phase;
        _commandBusy = false;
        if (action == 'start') _sessionReloadGeneration++;
        if (_liveSession?.sessionId != updated.sessionId ||
            _liveSession!.revision < updated.revision) {
          _liveSession = updated;
          _eventReloadGeneration++;
        }
        _armed = runningPhases.contains(_phase) ? updated.sessionId : null;
      });
      if (_armed != null)
        _poll = Timer(
          const Duration(milliseconds: 550),
          () => _command('poll', updated.sessionId),
        );
    } catch (_) {
      if (!mounted || generation != _generation) return;
      setState(() {
        _pause();
        _phase = 'disconnected';
        _fixtureActionError = 'Check the scale connection and pairing.';
      });
    }
  }

  late Future<ServiceHealth> _healthFuture;
  bool _saving = false;
  bool _fixtureBusy = false;
  String? _fixtureActionError;
  String? _resolvingEventId;
  bool _liveConnected = false;
  String? _liveError;
  String? _watchingSessionId;
  int _lastRevision = -1;
  static const _weightFreshnessDuration = Duration(milliseconds: 1500);
  String? _savedSessionId;
  MealSessionSnapshot? _liveSession;
  LiveWeightUpdate? _liveWeight;
  String? _lastWeightBootId;
  int? _lastWeightSequence;
  Timer? _weightFreshnessTimer;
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
    WidgetsBinding.instance.addObserver(this);
    _healthFuture = widget.api.health();
  }

  @override
  void didUpdateWidget(covariant ConnectedScanScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!widget.visible || oldWidget.api != widget.api) _pause();
    if (oldWidget.api != widget.api) {
      _healthFuture = widget.api.health();
      unawaited(_sessionSubscription?.cancel());
      _sessionSubscription = null;
      _watchingSessionId = null;
      _liveSession = null;
      _clearLiveWeight(resetSequence: true);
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
    WidgetsBinding.instance.removeObserver(this);
    _pause();
    _clearLiveWeight(resetSequence: true);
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

  void _clearLiveWeight({bool resetSequence = false}) {
    _weightFreshnessTimer?.cancel();
    _weightFreshnessTimer = null;
    _liveWeight = null;
    if (resetSequence) {
      _lastWeightBootId = null;
      _lastWeightSequence = null;
    }
  }

  void _watchSession(String sessionId, int initialRevision) {
    if (_watchingSessionId == sessionId) return;
    unawaited(_sessionSubscription?.cancel());
    _watchingSessionId = sessionId;
    _lastRevision = initialRevision;
    _liveSession = null;
    _clearLiveWeight(resetSequence: true);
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
                _clearLiveWeight();
                _liveError = 'Live updates are unavailable. The session snapshot remains readable.';
              });
            },
            onDone: () {
              if (!mounted || _watchingSessionId != sessionId) return;
              setState(() {
                _liveConnected = false;
                _clearLiveWeight();
              });
            },
          );
    } catch (_) {
      _clearLiveWeight();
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
    final weightUpdate = update.weight;
    if (weightUpdate != null) {
      if (update.revision < _lastRevision) return;
      final incoming = weightUpdate.weight;
      if (incoming != null) {
        if (_lastWeightBootId == incoming.bootId &&
            _lastWeightSequence != null &&
            incoming.sequence <= _lastWeightSequence!) {
          return;
        }
        _lastWeightBootId = incoming.bootId;
        _lastWeightSequence = incoming.sequence;
        _weightFreshnessTimer?.cancel();
        _weightFreshnessTimer = Timer(_weightFreshnessDuration, () {
          if (!mounted || _watchingSessionId != sessionId) return;
          setState(() {
            _liveWeight = null;
            _weightFreshnessTimer = null;
          });
        });
      } else {
        _weightFreshnessTimer?.cancel();
        _weightFreshnessTimer = null;
      }
      setState(() {
        _lastRevision = update.revision;
        _liveWeight = weightUpdate;
        _liveConnected = true;
        _liveError = null;
      });
      return;
    }
    final event = update.event;
    if (event == null || update.revision < _lastRevision) return;
    final previousEvent = _liveEvents[event.eventId];
    if (previousEvent != null && previousEvent.revision >= update.revision)
      return;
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
        final selection = await showDialog<_FoodResolutionSelection>(
          context: context,
          builder: (context) => _FoodCatalogPicker(
            api: widget.api,
            deltaMassG: event.deltaMassG,
            attributedMassG: session.attributedMassG,
          ),
        );
        if (!mounted || selection == null) return;
        final suffix =
            '${DateTime.now().microsecondsSinceEpoch}-${Random.secure().nextInt(1 << 20)}';
        pending = _PendingEventResolution(
          command: EventResolutionCommand(
            foodId: selection.food.foodId,
            resolutionId: 'resolve-$suffix',
            idempotencyKey: 'resolve-key-$suffix',
            expectedRevision: session.revision,
            resolvedAt: DateTime.now().toUtc(),
            assignedMassG: selection.assignedMassG,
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
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.scan,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: FutureBuilder<ServiceHealth>(
            future: _healthFuture,
            builder: (context, healthSnapshot) {
              final isFixture = healthSnapshot.data?.mode == 'fixture';
              final configured =
                  healthSnapshot.data?.mode == 'production' &&
                  healthSnapshot.data?.scale == 'ready' &&
                  healthSnapshot.data?.detector == 'ready';
              return ListView(
                padding: const EdgeInsets.fromLTRB(
                  SnSpace.page,
                  SnSpace.lg,
                  SnSpace.page,
                  SnSpace.xxl,
                ),
                children: [
                  _PageTitle(
                    eyebrow: isFixture ? 'FIXTURE MODE' : 'LIVE MEAL',
                    compact: configured,
                    title: configured ? 'Your plate' : 'Add to your plate.',
                    description: isFixture
                        ? 'No hardware is contacted.'
                        : 'Add one food type at a time.',
                  ),
                  const SizedBox(height: SnSpace.lg),
                  if (_fixtureActionError != null) ...[
                    _InlineMessage(
                      message: _fixtureActionError!,
                      isError: true,
                    ),
                    const SizedBox(height: 12),
                  ],
                  if (healthSnapshot.hasError) ...[
                    const _InlineMessage(
                      message: 'Backend unreachable. Check the service address and Wi-Fi connection.',
                      isError: true,
                    ),
                    const SizedBox(height: 12),
                  ] else if (healthSnapshot.data?.mode == 'production' &&
                      healthSnapshot.data?.scale == 'ready' &&
                      healthSnapshot.data?.detector != 'ready') ...[
                    const _InlineMessage(
                      message: 'Recognition is unavailable until the approved production model is configured.',
                      isError: true,
                    ),
                    const SizedBox(height: 12),
                  ] else if (healthSnapshot.data?.mode == 'production' &&
                      !configured) ...[
                    _ScaleConnectionStatus(scale: healthSnapshot.data!.scale),
                    const SizedBox(height: 12),
                  ],
                  _ReloadFutureBuilder<MealSessionSnapshot?>(
                    load: widget.api.currentSession,
                    reloadKey:
                        '${widget.api.endpoint}:$_sessionReloadGeneration',
                    builder: (context, snapshot, retry) {
                      if (snapshot.hasError) return _LoadError(onRetry: retry);
                      if (snapshot.connectionState != ConnectionState.done)
                        return const _LoadingPanel(
                          label: 'Checking the active session…',
                        );
                      final session = snapshot.data;
                      if (session == null) {
                        if (configured)
                          return Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              const SnScanRigArt(height: 172),
                              FilledButton.icon(
                                key: const ValueKey('live-start'),
                                onPressed: _commandBusy
                                    ? null
                                    : () => _command('start'),
                                icon: const Icon(Icons.play_arrow_rounded),
                                label: const Text('Start scan'),
                              ),
                              TextButton.icon(
                                icon: const Icon(Icons.link_rounded),
                                label: const Text('Pair scale'),
                                onPressed: () =>
                                    _pairScale(context, widget.api),
                              ),
                            ],
                          );
                        if (!isFixture)
                          return Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              const SnScanRigArt(height: 148),
                              OutlinedButton.icon(
                                icon: const Icon(Icons.link_rounded),
                                label: const Text('Pair scale'),
                                onPressed: () => _pairScale(
                                  context,
                                  widget.api,
                                  onPaired: () => setState(() {
                                    _healthFuture = widget.api.health();
                                  }),
                                ),
                              ),
                              TextButton.icon(
                                icon: const Icon(Icons.refresh_rounded),
                                label: const Text('Refresh status'),
                                onPressed: () => setState(() {
                                  _healthFuture = widget.api.health();
                                }),
                              ),
                            ],
                          );
                        if (isFixture) {
                          return SnCard(
                            color: SnColors.warm,
                            radius: SnRadius.hero,
                            padding: const EdgeInsets.all(SnSpace.page),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const SnScanRigArt(height: 128),
                                const SizedBox(height: SnSpace.md),
                                Text(
                                  'No fixture scan active',
                                  style: Theme.of(context).textTheme.titleLarge,
                                ),
                                const SizedBox(height: SnSpace.md),
                                SnPressScale(
                                  child: FilledButton.icon(
                                    key: const ValueKey(
                                      'fixture-start-session',
                                    ),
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
                                ),
                              ],
                            ),
                          );
                        }
                        return SnResultReveal(
                          child: SnCard(
                            color: SnColors.warm,
                            radius: SnRadius.hero,
                            padding: const EdgeInsets.all(SnSpace.lg),
                            child: Column(
                              children: [
                                const SnScanRigArt(height: 132),
                                const SizedBox(height: SnSpace.md),
                                Text(
                                  'No active scan',
                                  style: Theme.of(context).textTheme.titleLarge,
                                ),
                                const SizedBox(height: SnSpace.xs),
                                const Text('Live hardware unavailable.'),
                                TextButton.icon(
                                  onPressed: () => setState(() {
                                    _healthFuture = widget.api.health();
                                    _sessionReloadGeneration++;
                                  }),
                                  icon: const Icon(Icons.refresh),
                                  label: const Text('Retry connection'),
                                ),
                              ],
                            ),
                          ),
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
                      final liveWeight = _liveWeight;
                      final liveWeightReady = liveWeight?.isReady ?? false;
                      final liveScaleStable =
                          liveWeightReady &&
                          liveWeight!.weight!.stabilityState == 'stable';
                      final displayGramsText = liveWeightReady
                          ? _displayLiveWeight(
                              liveWeight!.weight!.calibratedGrams,
                            )
                          : null;
                      final liveScaleStatus = liveWeightReady
                          ? switch (liveWeight!.weight!.stabilityState) {
                              'stable' => 'ready',
                              'warming' => 'warming',
                              _ => 'unstable',
                            }
                          : liveWeight != null
                          ? liveWeight.state
                          : _liveError != null
                          ? 'offline'
                          : 'waiting';
                      final canSave =
                          (!configured ||
                              (!runningPhases.contains(_phase) ||
                                  _phase == 'waiting')) &&
                          tareAcknowledged &&
                          net > 0 &&
                          unresolved.abs() <= 0.5 &&
                          (status == 'ready' || status == 'review_required');
                      final isProcessing =
                          _phase == 'detecting' ||
                          _phase == 'settling' ||
                          const {
                            'stabilizing',
                            'capturing',
                            'processing',
                            'detecting',
                            'validating',
                          }.contains(status);
                      final statusTone = switch (status) {
                        'ready' || 'meal_updated' => SnTone.success,
                        'review_required' || 'awaiting_tare' => SnTone.warning,
                        'error' => SnTone.error,
                        _ => SnTone.info,
                      };
                      return Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          if (configured &&
                              (status == 'awaiting_tare' || status == 'ready')) ...[
                            LiveScanControls(
                              grams: displayGramsText,
                              phase: _phase,
                              awaitingTare: status == 'awaiting_tare',
                              busy: _commandBusy,
                              onCommand: (action) =>
                                  _command(action, current.sessionId),
                            ),
                            if (!liveScaleStable &&
                                (status != 'awaiting_tare' ||
                                    liveWeight != null)) ...[
                              const SizedBox(height: SnSpace.sm),
                              _ScaleConnectionStatus(
                                scale: liveScaleStatus,
                                showNotConfigured: true,
                              ),
                            ],
                          ] else
                            _ScanStageStrip(
                              status: status,
                              saved: _savedSessionId == current.sessionId,
                            ),
                          if (configured &&
                              !runningPhases.contains(_phase) &&
                              !_saving &&
                              !_commandBusy &&
                              const {
                                'ready',
                                'awaiting_tare',
                                'review_required',
                              }.contains(status))
                            TextButton(
                              onPressed: () => _discardScan(current),
                              child: const Text('Discard scan'),
                            ),
                          if (configured && status == 'ready') ...[
                            const SizedBox(height: SnSpace.md),
                            if (current.attributedMassG.isNotEmpty ||
                                isProcessing)
                              _ActiveMealSummary(
                                session: current,
                                isProcessing: isProcessing,
                              )
                            else
                              const Center(
                                child: SnFoodPlate(ingredients: {}, size: 150),
                              ),
                            const SizedBox(height: SnSpace.md),
                          ] else if (!configured ||
                              status != 'awaiting_tare') ...[
                            const SizedBox(height: SnSpace.md),
                            SnCard(
                              color: SnColors.warm,
                              radius: SnRadius.hero,
                              padding: const EdgeInsets.all(SnSpace.lg),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      const Expanded(
                                        child: _DataLabel(label: 'Meal status'),
                                      ),
                                      SnStatusBadge(
                                        label: _scanStatusLabel(status),
                                        tone: statusTone,
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: SnSpace.md),
                                  Row(
                                    crossAxisAlignment: CrossAxisAlignment.end,
                                    children: [
                                      if (!liveWeightReady)
                                        Expanded(
                                          child: _ScaleConnectionStatus(
                                            scale: liveScaleStatus,
                                            showNotConfigured: true,
                                          ),
                                        )
                                      else
                                        Expanded(
                                          child: SnWeightMetric(
                                            key: const ValueKey(
                                              'scan-measured-weight',
                                            ),
                                            label: 'Measured weight',
                                            valueText: displayGramsText!,
                                            unit: 'g',
                                            style: SnText.heroMetric(context)
                                                .copyWith(fontSize: 44),
                                          ),
                                        ),
                                      if (unresolved.abs() > 0.5)
                                        Text(
                                          '${_displayNumber(unresolved.abs())} g to review',
                                          style: Theme.of(context)
                                              .textTheme
                                              .bodySmall
                                              ?.copyWith(
                                                color: SnColors.warning,
                                                fontWeight: FontWeight.w700,
                                              ),
                                        ),
                                    ],
                                  ),
                                  if (liveWeightReady && !liveScaleStable) ...[
                                    const SizedBox(height: SnSpace.sm),
                                    _ScaleConnectionStatus(
                                      scale: liveScaleStatus,
                                      showNotConfigured: true,
                                    ),
                                  ],
                                  if (_liveError != null ||
                                      !_liveConnected) ...[
                                    const SizedBox(height: SnSpace.md),
                                    const Divider(
                                      height: 1,
                                      color: SnColors.border,
                                    ),
                                    const SizedBox(height: SnSpace.sm),
                                    _StateLine(
                                      label: 'Live updates',
                                      state: _liveError == null
                                          ? 'connecting'
                                          : 'unavailable',
                                    ),
                                  ],
                                  if (_liveError != null) ...[
                                    const SizedBox(height: SnSpace.xs),
                                    Text(
                                      _liveError!,
                                      style: Theme.of(context)
                                          .textTheme
                                          .bodySmall,
                                    ),
                                  ],
                                ],
                              ),
                            ),
                            const SizedBox(height: SnSpace.md),
                            _ActiveMealSummary(
                              session: current,
                              isProcessing: isProcessing,
                            ),
                            const SizedBox(height: 12),
                          ],
                          if (isFixture && status == 'awaiting_tare')
                            _Panel(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'Empty plate tare',
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium,
                                  ),
                                  const SizedBox(height: 6),
                                  const Text('Synthetic zero reading.'),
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
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  Text(
                                    'Test foods',
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium,
                                  ),
                                  const SizedBox(height: SnSpace.xs),
                                  const SizedBox(height: SnSpace.md),
                                  Wrap(
                                    spacing: SnSpace.sm,
                                    runSpacing: SnSpace.sm,
                                    children: [
                                      OutlinedButton.icon(
                                        key: const ValueKey(
                                          'fixture-add-apple-100g',
                                        ),
                                        onPressed: _fixtureBusy
                                            ? null
                                            : () => _addFixtureFood(
                                                current,
                                                'apple_raw',
                                                100,
                                              ),
                                        icon: const SnFoodVector(
                                          foodId: 'apple_raw',
                                          size: 22,
                                        ),
                                        label: const Text('Raw apple · 100 g'),
                                      ),
                                      OutlinedButton.icon(
                                        key: const ValueKey(
                                          'fixture-add-apple-50g',
                                        ),
                                        onPressed: _fixtureBusy
                                            ? null
                                            : () => _addFixtureFood(
                                                current,
                                                'apple_raw',
                                                50,
                                              ),
                                        icon: const SnFoodVector(
                                          foodId: 'apple_raw',
                                          size: 22,
                                        ),
                                        label: const Text('Raw apple · 50 g'),
                                      ),
                                      OutlinedButton.icon(
                                        key: const ValueKey(
                                          'fixture-add-strawberry-80g',
                                        ),
                                        onPressed: _fixtureBusy
                                            ? null
                                            : () => _addFixtureFood(
                                                current,
                                                'strawberry_raw',
                                                80,
                                              ),
                                        icon: const SnFoodVector(
                                          foodId: 'strawberry_raw',
                                          size: 22,
                                        ),
                                        label: const Text('Strawberry · 80 g'),
                                      ),
                                    ],
                                  ),
                                ],
                              ),
                            ),
                          if (isFixture &&
                              (status == 'awaiting_tare' || status == 'ready'))
                            const SizedBox(height: 12),
                          if (_savedSessionId == current.sessionId)
                            const SnResultReveal(
                              child: SnStateBlock(
                                icon: Icons.check_circle_outline_rounded,
                                iconWidget: const SnSaveCheck(size: 24),
                                tone: SnTone.success,
                                title: 'Meal saved',
                                body: 'Saved to your diary.',
                              ),
                            )
                          else if (status == 'awaiting_tare' &&
                              !isFixture &&
                              !configured)
                            const SnStateBlock(
                              icon: Icons.pan_tool_alt_outlined,
                              tone: SnTone.warning,
                              title: 'Waiting for a verified tare',
                              body: 'No live scale source. Tare requires a validated reading.',
                            )
                          else if (status == 'awaiting_tare')
                            const SizedBox.shrink()
                          else if (canSave)
                            SnPressScale(
                              child: FilledButton.icon(
                                key: const ValueKey('save-live-meal'),
                                onPressed: _saving
                                    ? null
                                    : () {
                                        _pause();
                                        _save(current);
                                      },
                                icon: const Icon(Icons.bookmark_add_outlined),
                                label: Text(
                                  _saving
                                      ? 'Saving…'
                                      : isFixture
                                      ? 'Save test meal'
                                      : 'Save meal',
                                ),
                              ),
                            )
                          else
                            const SnStateBlock(
                              icon: Icons.rate_review_outlined,
                              tone: SnTone.warning,
                              title: 'Review required',
                              body:
                                  'Resolve unassigned mass and pending events.',
                            ),
                          const SizedBox(height: 12),
                          _ReloadFutureBuilder<List<MealEvent>>(
                            load: () => widget.api.events(session.sessionId),
                            reloadKey:
                                '${session.sessionId}:$_eventReloadGeneration',
                            builder: (context, events, retry) {
                              if (events.hasError)
                                return _LoadError(onRetry: retry);
                              if (!events.hasData) {
                                if (events.connectionState !=
                                    ConnectionState.done) {
                                  return const _LoadingPanel(
                                    label: 'Loading meal events…',
                                  );
                                }
                                if (_liveEvents.isEmpty) {
                                  return const SizedBox.shrink();
                                }
                              }
                              final byId = <String, MealEvent>{
                                ..._liveEvents,
                                for (final event
                                    in events.data ?? <MealEvent>[])
                                  event.eventId: event,
                              };
                              if (byId.isEmpty) {
                                return const SizedBox.shrink();
                              }
                              final displayedEvents =
                                  byId.values
                                      .where(
                                        (event) =>
                                            current.status ==
                                                'review_required' &&
                                            event.status == 'unresolved' &&
                                            event.deltaMassG != 0,
                                      )
                                      .toList()
                                    ..sort(
                                      (left, right) => left.revision.compareTo(
                                        right.revision,
                                      ),
                                    );
                              if (displayedEvents.isEmpty) {
                                return const SizedBox.shrink();
                              }
                              return _Panel(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Changes to review',
                                      style: Theme.of(context)
                                          .textTheme
                                          .titleMedium,
                                    ),
                                    const SizedBox(height: SnSpace.xs),
                                    ...displayedEvents.map((event) {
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
                                              leading: event.foodId != null
                                                  ? SnFoodVector(
                                                      foodId: event.foodId!,
                                                      size: 32,
                                                    )
                                                  : null,
                                              title: Text(
                                                event.foodId == null
                                                    ? 'Unassigned weight'
                                                    : foodDisplayName(
                                                        event.foodId!,
                                                      ),
                                              ),
                                              subtitle: Text(
                                                '${event.deltaMassG < 0 ? 'Remove' : 'Add'} ${_displayNumber(event.deltaMassG.abs())} g',
                                              ),
                                            ),
                                            Align(
                                              alignment: Alignment.centerRight,
                                              child: TextButton.icon(
                                                key: ValueKey(
                                                  'review-event-${event.eventId}',
                                                ),
                                                onPressed:
                                                    _resolvingEventId == null
                                                    ? () => _reviewEvent(
                                                        current,
                                                        event,
                                                      )
                                                    : null,
                                                icon: isResolving
                                                    ? const Icon(
                                                        Icons
                                                            .hourglass_top_rounded,
                                                      )
                                                    : const Icon(
                                                        Icons
                                                            .fact_check_outlined,
                                                      ),
                                                label: Text(
                                                  isResolving
                                                      ? 'Reviewing…'
                                                      : canRetry
                                                      ? 'Retry assignment'
                                                      : 'Assign food',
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
          ),
        ),
      ),
    );
  }
}

class _PendingEventResolution {
  const _PendingEventResolution({required this.command});

  final EventResolutionCommand command;
}

class _FoodResolutionSelection {
  const _FoodResolutionSelection({
    required this.food,
    required this.assignedMassG,
  });

  final FoodCatalogItem food;
  final double assignedMassG;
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
  late final TextEditingController _assignedMassController;
  List<FoodCatalogItem> _foods = const [];
  bool _loading = true;
  String? _error;
  int _requestGeneration = 0;
  double? _assignedMassG;
  FoodCatalogItem? _selectedFood;

  double get _maximumMassG => widget.deltaMassG.abs();

  @override
  void initState() {
    super.initState();
    _assignedMassG = _maximumMassG;
    _assignedMassController = TextEditingController(
      text: _massText(_maximumMassG),
    );
    unawaited(_search());
  }

  @override
  void dispose() {
    _queryController.dispose();
    _assignedMassController.dispose();
    super.dispose();
  }

  String _massText(double grams) => grams == 0
      ? '0'
      : grams.toStringAsFixed(3).replaceFirst(RegExp(r'\.?0+$'), '');

  void _onAssignedMassChanged(String text) {
    final parsed = double.tryParse(text.trim());
    final valid =
        parsed != null &&
        parsed.isFinite &&
        parsed >= 0.001 &&
        parsed <= _maximumMassG;
    setState(() => _assignedMassG = valid ? parsed : null);
  }

  void _adjustAssignedMass(double amountG) {
    final current = _assignedMassG;
    if (current == null) return;
    final updated = (current + amountG).clamp(0.001, _maximumMassG).toDouble();
    if ((updated - current).abs() < 0.0005) return;
    final text = _massText(updated);
    _assignedMassController.value = TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
    setState(() => _assignedMassG = updated);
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

  bool _wouldGoNegative(FoodCatalogItem food) {
    final amount = _assignedMassG;
    if (widget.deltaMassG >= 0 || amount == null) return false;
    return (widget.attributedMassG[food.foodId] ?? 0) - amount < -0.0005;
  }

  void _confirmSelection() {
    final food = _selectedFood;
    final amount = _assignedMassG;
    if (food == null || amount == null || _wouldGoNegative(food)) return;
    Navigator.of(context).pop(
      _FoodResolutionSelection(
        food: food,
        assignedMassG: widget.deltaMassG < 0 ? -amount : amount,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final contentHeight = min(
      420.0,
      MediaQuery.sizeOf(context).height * 0.72,
    ).toDouble();
    return AlertDialog(
      title: const Text('Review measured change'),
      content: SizedBox(
        width: 480,
        height: contentHeight,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              _assignedMassG == null
                  ? 'Measured change: ${widget.deltaMassG > 0 ? '+' : ''}${_displayNumber(widget.deltaMassG)} g.'
                  : 'Measured ${widget.deltaMassG > 0 ? '+' : ''}${_displayNumber(widget.deltaMassG)} g · ${_displayNumber(widget.deltaMassG - (widget.deltaMassG < 0 ? -_assignedMassG! : _assignedMassG!))} g unassigned',
              key: const ValueKey('review-mass-remainder'),
              style: Theme.of(context).textTheme.bodySmall,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            const SizedBox(height: 4),
            Row(
              children: [
                IconButton(
                  key: const ValueKey('review-mass-decrease'),
                  tooltip: 'Assign 1 g less',
                  onPressed: _assignedMassG == null || _assignedMassG! <= 0.001
                      ? null
                      : () => _adjustAssignedMass(-1),
                  icon: const Icon(Icons.remove_rounded),
                ),
                Expanded(
                  child: TextField(
                    key: const ValueKey('review-assigned-mass'),
                    controller: _assignedMassController,
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                    inputFormatters: [
                      FilteringTextInputFormatter.allow(RegExp(r'[0-9.]')),
                    ],
                    onChanged: _onAssignedMassChanged,
                    decoration: InputDecoration(
                      labelText: 'Mass to assign',
                      suffixText: 'g',
                      errorText: _assignedMassG == null
                          ? 'Enter 0.001–${_displayNumber(_maximumMassG)} g'
                          : null,
                    ),
                  ),
                ),
                IconButton(
                  key: const ValueKey('review-mass-increase'),
                  tooltip: 'Assign 1 g more',
                  onPressed:
                      _assignedMassG == null ||
                          _assignedMassG! >= _maximumMassG - 0.0005
                      ? null
                      : () => _adjustAssignedMass(1),
                  icon: const Icon(Icons.add_rounded),
                ),
              ],
            ),
            const SizedBox(height: 4),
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
                child: Center(
                  child: Text(_error!, textAlign: TextAlign.center),
                ),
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
                    final sourceLabel = food.source.replaceFirst(
                      'USDA FoodData Central',
                      'USDA',
                    );
                    final recordLabel =
                        (food.sourceRecordId?.trim().isNotEmpty ?? false)
                        ? food.sourceRecordId!.trim()
                        : 'verified record';
                    final energyLabel = energy == null
                        ? 'energy unavailable'
                        : '${_displayNumber(energy)} kcal / 100 g';
                    final preparation = food.preparation?.trim();
                    final mappingNote = food.mappingNote?.trim();
                    return ListTile(
                      key: ValueKey('catalog-food-${food.foodId}'),
                      enabled: !insufficientMass,
                      selected: _selectedFood?.foodId == food.foodId,
                      leading: SnFoodVector(foodId: food.foodId, size: 38),
                      title: Text(foodDisplayName(food.foodId)),
                      isThreeLine: false,
                      dense: true,
                      visualDensity: VisualDensity.compact,
                      minVerticalPadding: 4,
                      subtitle: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text('$sourceLabel · $recordLabel · $energyLabel'),
                          if (preparation != null && preparation.isNotEmpty)
                            Text('Default prep: $preparation'),
                          if (mappingNote != null && mappingNote.isNotEmpty)
                            Padding(
                              padding: const EdgeInsets.only(top: 2),
                              child: Text(
                                mappingNote,
                                style: const TextStyle(
                                  color: SnColors.warning,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ),
                          if (insufficientMass)
                            const Padding(
                              padding: EdgeInsets.only(top: 2),
                              child: Text(
                                'Attributed mass is insufficient for this removal.',
                              ),
                            ),
                        ],
                      ),
                      trailing: _selectedFood?.foodId == food.foodId
                          ? const Icon(Icons.check_circle_rounded)
                          : null,
                      onTap: insufficientMass
                          ? null
                          : () => setState(() => _selectedFood = food),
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
        FilledButton(
          key: const ValueKey('confirm-food-resolution'),
          onPressed:
              _selectedFood == null ||
                  _assignedMassG == null ||
                  _wouldGoNegative(_selectedFood!)
              ? null
              : _confirmSelection,
          child: const Text('Assign change'),
        ),
      ],
    );
  }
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
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.diary,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: ListView(
            key: ValueKey('connected-diary-$reloadKey'),
            padding: const EdgeInsets.fromLTRB(
              SnSpace.page,
              SnSpace.xl,
              SnSpace.page,
              SnSpace.xxl,
            ),
            children: [
              const _PageTitle(
                eyebrow: 'SAVED MEALS',
                title: 'Diary',
                description: 'Saved meals only.',
                compact: true,
              ),
              const SizedBox(height: SnSpace.lg),
              _ReloadFutureBuilder<List<SavedMeal>>(
                load: () => api.history(),
                reloadKey: reloadKey,
                builder: (context, snapshot, retry) {
                  if (snapshot.hasError) return _LoadError(onRetry: retry);
                  if (!snapshot.hasData) {
                    return const _LoadingPanel(label: 'Loading your diary…');
                  }
                  final meals = snapshot.data!
                      .where((meal) => !meal.isDeleted)
                      .toList(growable: false);
                  if (meals.isEmpty) {
                    return SnResultReveal(
                      child: SnCard(
                        color: SnColors.warm,
                        radius: SnRadius.card,
                        padding: const EdgeInsets.all(SnSpace.lg),
                        child: Row(
                          children: [
                            const SnEmptyPlateArt(size: 60),
                            const SizedBox(width: SnSpace.lg),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'No saved meals yet',
                                    style: Theme.of(context)
                                        .textTheme
                                        .titleMedium,
                                  ),
                                  const SizedBox(height: SnSpace.xs),
                                  Text(
                                    'Save a meal to start your diary.',
                                    style: Theme.of(context)
                                        .textTheme
                                        .bodyMedium,
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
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
          ),
        ),
      ),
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
      final reduceMotion =
          MediaQuery.maybeDisableAnimationsOf(context) ?? false;
      final changed = await Navigator.of(context).push<bool>(
        _snPageRoute<bool>(
          builder: (context) => _SavedMealDetailScreen(
            api: api,
            initialMeal: detail,
            onChanged: onChanged,
          ),
          reduceMotion: reduceMotion,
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
                SnStatusBadge(
                  label: meal.nutritionComplete ? 'COMPLETE' : 'PARTIAL',
                  tone: meal.nutritionComplete
                      ? SnTone.success
                      : SnTone.warning,
                ),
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
                          'Illustrative plate · sources in details.',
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

  void _adjustIngredientMass(String foodId, double adjustmentG) {
    if (_busy) return;
    final controller = _massControllers[foodId];
    final current = double.tryParse(controller?.text.trim() ?? '');
    if (controller == null || current == null || !current.isFinite) return;
    final updated = (current + adjustmentG).clamp(0.0, _meal.netMassG);
    if ((updated - current).abs() < 0.0005) return;
    final text = _gramsInput(updated);
    controller.value = TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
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
      body: SnEditorialBackdrop(
        variant: SnBackdropVariant.diary,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(
            SnSpace.page,
            SnSpace.lg,
            SnSpace.page,
            SnSpace.xxl,
          ),
          children: [
            const _DataLabel(label: 'SAVED MEAL'),
            const SizedBox(height: SnSpace.sm),
            Text(title, style: Theme.of(context).textTheme.headlineSmall),
            if (ingredients.isNotEmpty) ...[
              const SizedBox(height: SnSpace.md),
              SnResultReveal(
                child: SnCard(
                  color: SnColors.warm,
                  radius: SnRadius.hero,
                  padding: const EdgeInsets.all(SnSpace.lg),
                  child: Column(
                    children: [
                      Center(
                        child: SnFoodPlate(
                          ingredients: {
                            for (final item in ingredients)
                              item.foodId: item.massG,
                          },
                          size: 180,
                        ),
                      ),
                      const SizedBox(height: SnSpace.sm),
                      Text(
                        'Illustrative plate; scale measures grams.',
                        textAlign: TextAlign.center,
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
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
                    const SizedBox(height: SnSpace.md),
                    ...nutrients.map(
                      (entry) => Padding(
                        padding: const EdgeInsets.symmetric(
                          vertical: SnSpace.xs,
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                _nutrientLabel(entry.key),
                                style: Theme.of(context).textTheme.bodyMedium,
                              ),
                            ),
                            Text(
                              entry.value == null
                                  ? '—'
                                  : '${_displayNumber(entry.value!)} ${_nutrientUnit(entry.key)}',
                              style: Theme.of(context).textTheme.titleSmall
                                  ?.copyWith(fontFeatures: SnText.tabular),
                            ),
                          ],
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
            const SizedBox(height: SnSpace.lg),
            Text(
              'Total mass is measured by the scale; nutrition values are sourced estimates.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ),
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
              Row(
                children: [
                  IconButton.filledTonal(
                    key: ValueKey('meal-edit-decrease-${ingredient.foodId}'),
                    tooltip: 'Decrease ${_foodLabel(ingredient.foodId)} by 1 g',
                    onPressed: _busy
                        ? null
                        : () => _adjustIngredientMass(ingredient.foodId, -1),
                    icon: const Icon(Icons.remove_rounded),
                  ),
                  const SizedBox(width: 4),
                  Expanded(
                    child: TextField(
                      key: ValueKey('meal-edit-amount-${ingredient.foodId}'),
                      controller: _massControllers[ingredient.foodId],
                      enabled: !_busy,
                      keyboardType: const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      inputFormatters: [
                        FilteringTextInputFormatter.allow(RegExp(r'[0-9.]')),
                      ],
                      decoration: const InputDecoration(
                        labelText: 'Attributed grams',
                        suffixText: 'g',
                      ),
                    ),
                  ),
                  const SizedBox(width: 4),
                  IconButton.filledTonal(
                    key: ValueKey('meal-edit-increase-${ingredient.foodId}'),
                    tooltip: 'Increase ${_foodLabel(ingredient.foodId)} by 1 g',
                    onPressed: _busy
                        ? null
                        : () => _adjustIngredientMass(ingredient.foodId, 1),
                    icon: const Icon(Icons.add_rounded),
                  ),
                ],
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
    final initialsSource =
        (user.displayName != null && user.displayName!.trim().isNotEmpty)
        ? user.displayName!.trim()
        : user.email;
    final initials = initialsSource.isNotEmpty
        ? initialsSource[0].toUpperCase()
        : 'S';
    return SnEditorialBackdrop(
      variant: SnBackdropVariant.profile,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 540),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(
              SnSpace.page,
              SnSpace.xl,
              SnSpace.page,
              SnSpace.xxl,
            ),
            children: [
              const _PageTitle(
                eyebrow: 'ACCOUNT & DEVICES',
                title: 'Profile',
                description: 'Local service and device status.',
                compact: true,
              ),
              const SizedBox(height: SnSpace.lg),
              const SnResultReveal(
                child: SnCard(
                  color: SnColors.warm,
                  radius: SnRadius.hero,
                  padding: EdgeInsets.all(SnSpace.md),
                  child: SnProfileSystemArt(height: 92),
                ),
              ),
              const SizedBox(height: SnSpace.md),
              SnCard(
                padding: const EdgeInsets.all(SnSpace.page),
                child: Row(
                  children: [
                    CircleAvatar(
                      radius: 26,
                      backgroundColor: SnColors.soft,
                      foregroundColor: SnColors.pressed,
                      child: Text(
                        initials,
                        style: const TextStyle(
                          fontSize: 20,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                    const SizedBox(width: SnSpace.lg),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const _DataLabel(label: 'SIGNED IN'),
                          const SizedBox(height: 4),
                          if (user.displayName != null &&
                              user.displayName!.isNotEmpty) ...[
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
                  ],
                ),
              ),
              const SizedBox(height: SnSpace.md),
              _ReloadFutureBuilder<List<Object>>(
                load: () => Future.wait<Object>([
                  api.health(),
                  api.devices(),
                  api.goals(),
                ]),
                reloadKey: reloadKey,
                builder: (context, snapshot, retry) {
                  if (snapshot.hasError) return _LoadError(onRetry: retry);
                  if (!snapshot.hasData) {
                    return const _LoadingPanel(
                      label: 'Checking local devices…',
                    );
                  }
                  final health = snapshot.data![0] as ServiceHealth;
                  final devices = snapshot.data![1] as List<DeviceState>;
                  final goals = snapshot.data![2] as GoalSettings;
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      SnCard(
                        padding: const EdgeInsets.all(SnSpace.page),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const ScaleModelPreview(size: 150),
                            const SizedBox(height: SnSpace.sm),
                            Text(
                              'Local hardware',
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                            const SizedBox(height: SnSpace.md),
                            _StateLine(label: 'API', state: health.api),
                            _StateLine(label: 'Camera', state: health.camera),
                            _StateLine(label: 'Scale', state: health.scale),
                            _StateLine(label: 'Model', state: health.detector),
                            const SizedBox(height: SnSpace.sm),
                            Text(
                              devices.isEmpty
                                  ? 'No device is registered to this account.'
                                  : devices
                                        .map(
                                          (item) =>
                                              '${item.deviceId}: ${item.state}',
                                        )
                                        .join('\n'),
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: SnSpace.md),
                      _GoalsForm(api: api, goals: goals, onUpdated: onUpdated),
                    ],
                  );
                },
              ),
              const SizedBox(height: SnSpace.lg),
              SnCard(
                padding: const EdgeInsets.all(SnSpace.page),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const _DataLabel(label: 'ABOUT SMART NUTRITION'),
                    const SizedBox(height: SnSpace.sm),
                    Text(
                      'Smart Nutrition · v0.1.0',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: SnSpace.xs),
                    Text(
                      'Scale weight · sourced nutrition estimates.',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: SnSpace.md),
              Text(
                'Active drafts stay on the service when you sign out.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: SnSpace.sm),
              OutlinedButton.icon(
                key: const ValueKey('connected-logout'),
                style: OutlinedButton.styleFrom(
                  foregroundColor: SnColors.error,
                  side: const BorderSide(color: SnColors.error, width: 1.4),
                ),
                onPressed: onLogout,
                icon: const Icon(Icons.logout_rounded),
                label: const Text('Sign out'),
              ),
            ],
          ),
        ),
      ),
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
            'Optional personal targets.',
            style: Theme.of(context).textTheme.bodySmall,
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
  const _BrandMark({this.showIcon = true});

  final bool showIcon;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        if (showIcon) ...[
          const SnPlateMark(size: 32),
          const SizedBox(width: 12),
        ],
        Flexible(
          child: Text(
            'SMART NUTRITION',
            style: Theme.of(context).textTheme.titleMedium
                ?.copyWith(letterSpacing: 1.4, fontWeight: FontWeight.w800),
          ),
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
    this.compact = false,
  });

  final String eyebrow;
  final String title;
  final String description;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final titleWidget = Text(
      title,
      style: Theme.of(context).textTheme.headlineSmall,
    );
    if (compact) return titleWidget;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          eyebrow,
          style: Theme.of(context).textTheme.labelLarge
              ?.copyWith(color: SnColors.pressed, letterSpacing: 1),
        ),
        const SizedBox(height: 7),
        titleWidget,
        const SizedBox(height: 7),
        Text(description, style: Theme.of(context).textTheme.bodyMedium),
      ],
    );
  }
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
  Widget build(BuildContext context) => SnCard(
    color: SnColors.warm,
    padding: const EdgeInsets.all(SnSpace.page),
    child: Row(
      children: [
        Container(
          width: 40,
          height: 40,
          decoration: const BoxDecoration(
            color: SnColors.soft,
            shape: BoxShape.circle,
          ),
          alignment: Alignment.center,
          child: const SnPlateMark(size: 22),
        ),
        const SizedBox(width: SnSpace.md),
        Expanded(
          child: Text(label, style: Theme.of(context).textTheme.bodyMedium),
        ),
        const SizedBox(width: SnSpace.sm),
        const SizedBox.square(
          dimension: 18,
          child: CircularProgressIndicator(strokeWidth: 2),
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
  Widget build(BuildContext context) => SnStateBlock(
    icon: Icons.cloud_off_outlined,
    tone: SnTone.error,
    title: 'Service unavailable',
    body: 'Could not load account data. Check your local service.',
    actionLabel: 'Retry',
    onAction: onRetry,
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

class _StateLine extends StatelessWidget {
  const _StateLine({required this.label, required this.state});

  final String label;
  final String state;

  @override
  Widget build(BuildContext context) {
    final normalized = state.trim().toLowerCase();
    final tone = switch (normalized) {
      'ok' || 'connected' || 'ready' || 'healthy' => SnTone.success,
      'connecting' ||
      'unknown' ||
      'unconfigured' ||
      'fixture' => SnTone.warning,
      'offline' || 'unavailable' || 'error' || 'disconnected' => SnTone.error,
      _ => SnTone.neutral,
    };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: LayoutBuilder(
        builder: (context, constraints) {
          final title = Text(
            label,
            style: Theme.of(context).textTheme.titleMedium,
          );
          final badge = SnStatusBadge(
            label: state.replaceAll('_', ' '),
            tone: tone,
          );
          if (constraints.maxWidth <
              MediaQuery.textScalerOf(context).scale(240)) {
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [title, const SizedBox(height: 4), badge],
            );
          }
          return Row(
            children: [
              Expanded(child: title),
              const SizedBox(width: 8),
              badge,
            ],
          );
        },
      ),
    );
  }
}

class _ScanStageStrip extends StatelessWidget {
  const _ScanStageStrip({required this.status, required this.saved});

  final String status;
  final bool saved;

  @override
  Widget build(BuildContext context) {
    final activeIndex = saved
        ? 3
        : switch (status) {
            'awaiting_tare' => 0,
            'ready' => 1,
            'stabilizing' ||
            'capturing' ||
            'processing' ||
            'detecting' ||
            'validating' ||
            'meal_updated' => 2,
            'review_required' => 3,
            _ => 1,
          };
    const steps = ['Tare', 'Food', 'Review', 'Save'];
    return ExcludeSemantics(
      child: Row(
        children: List.generate(steps.length, (index) {
          final completed = index < activeIndex || (saved && index == 3);
          final current = index == activeIndex && !saved;
          final barColor = completed
              ? SnColors.success
              : current
              ? SnColors.primary
              : SnColors.border;
          final textColor = completed
              ? SnColors.success
              : current
              ? SnColors.pressed
              : SnColors.muted;
          return Expanded(
            child: Padding(
              padding: EdgeInsets.only(right: index < steps.length - 1 ? 6 : 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    height: 4,
                    decoration: BoxDecoration(
                      color: barColor,
                      borderRadius: BorderRadius.circular(SnRadius.pill),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    steps[index],
                    textAlign: TextAlign.center,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: current || completed
                          ? FontWeight.w700
                          : FontWeight.w500,
                      color: textColor,
                    ),
                  ),
                ],
              ),
            ),
          );
        }),
      ),
    );
  }
}

String _goalText(Object? value) => value == null ? '' : _displayNumber(value);

String _displayLiveWeight(double grams) =>
    _displayNumber(grams.abs() <= 0.3 ? 0.0 : grams);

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

PageRoute<T> _snPageRoute<T>({
  required WidgetBuilder builder,
  required bool reduceMotion,
}) {
  return PageRouteBuilder<T>(
    transitionDuration: reduceMotion ? Duration.zero : SnDuration.screen,
    reverseTransitionDuration: reduceMotion ? Duration.zero : SnDuration.screen,
    pageBuilder: (context, _, _) => builder(context),
    transitionsBuilder: (context, animation, _, child) {
      if (reduceMotion) return child;
      final curved = CurvedAnimation(parent: animation, curve: SnCurve.ease);
      return FadeTransition(
        opacity: curved,
        child: SlideTransition(
          position: Tween<Offset>(
            begin: const Offset(0.04, 0),
            end: Offset.zero,
          ).animate(curved),
          child: child,
        ),
      );
    },
  );
}
