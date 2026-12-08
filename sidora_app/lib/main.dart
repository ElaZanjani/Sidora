// ignore_for_file: deprecated_member_use, unused_field
import 'config.dart';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';
import 'sos_page.dart';
import 'contacts_page.dart';
import 'guide_page.dart';
import 'konum_page.dart';
import 'yardimcilar.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await AppSettings.loadServerUrl();
  runApp(const SidoraApp());
}

class SidoraApp extends StatefulWidget {
  const SidoraApp({super.key});

  @override
  State<SidoraApp> createState() => _SidoraAppState();
}

class _SidoraAppState extends State<SidoraApp> {
  void _yenile() => setState(() {});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Sidora',
      debugShowCheckedModeBanner: false,
      themeMode: AppSettings.isDarkMode ? ThemeMode.dark : ThemeMode.light,
      theme: ThemeData(
        brightness: Brightness.light,
        scaffoldBackgroundColor: const Color(0xFFF7F9F8),
        canvasColor: const Color(0xFFF7F9F8),
        cardColor: Colors.white,
        dialogBackgroundColor: Colors.white,
        fontFamily: 'SF Pro Display',
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF0D3B2E)),
      ),
      darkTheme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: const Color(0xFF121815),
        canvasColor: const Color(0xFF121815),
        cardColor: const Color(0xFF1B2420),
        dialogBackgroundColor: const Color(0xFF1B2420),
        fontFamily: 'SF Pro Display',
        colorScheme: ColorScheme.fromSeed(
            seedColor: const Color(0xFF2E8B57), brightness: Brightness.dark),
      ),
      home: AnaEkrani(onThemeChanged: _yenile),
    );
  }
}

class AnaEkrani extends StatefulWidget {
  final VoidCallback onThemeChanged;
  const AnaEkrani({super.key, required this.onThemeChanged});

  @override
  State<AnaEkrani> createState() => _AnaEkraniState();
}

class _AnaEkraniState extends State<AnaEkrani> {
  int _seciliIndeks = 0;
  int _muhurYenile = 0; // Mühür sekmesine her geçişte artar -> liste yeniden yüklenir

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _rizaKontrol());
  }

  Future<void> _sunucuAyariAc() async {
    final bool isEn = AppSettings.isEnglish;
    final controller = TextEditingController(text: AppSettings.serverUrl);

    final kaydedildi = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(isEn ? 'Server Address' : 'Sunucu Adresi'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              isEn
                  ? 'Enter PC IP and port (e.g. http://172.19.95.222:8000):'
                  : 'Bilgisayar IP ve portunu girin (ör. http://172.19.95.222:8000):',
              style: const TextStyle(fontSize: 12),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: controller,
              keyboardType: TextInputType.url,
              decoration: const InputDecoration(
                hintText: 'http://172.19.95.222:8000',
                border: OutlineInputBorder(),
                isDense: true,
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(isEn ? 'Cancel' : 'İptal'),
          ),
          FilledButton(
            onPressed: () async {
              await AppSettings.setServerUrl(controller.text);
              if (ctx.mounted) Navigator.of(ctx).pop(true);
            },
            child: Text(isEn ? 'Save' : 'Kaydet'),
          ),
        ],
      ),
    );

    controller.dispose();

    if (kaydedildi == true && mounted) {
      setState(() {
        if (_seciliIndeks == 3) _muhurYenile++;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            isEn
                ? 'Saved: ${AppSettings.serverUrl}'
                : 'Kaydedildi: ${AppSettings.serverUrl}',
          ),
          duration: const Duration(seconds: 2),
        ),
      );
    }
  }

  Future<void> _rizaKontrol() async {
    if (await rizaVarMi() || !mounted) return;
    final bool isEn = AppSettings.isEnglish;
    final kabul = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: Text(isEn ? 'Privacy notice & consent' : 'Aydınlatma ve açık rıza'),
        content: SingleChildScrollView(
          child: Text(isEn
              ? 'Sidora records short audio clips when you trigger SOS. The audio is uploaded to the Sidora server, '
                'sealed with a SHA-256 hash chain, and analysed (speech-to-text and text classification). '
                'Your location is used only when you ask for help, to build a message to your own saved contacts. '
                'Data is not sold or shared with third parties. This is a university graduation prototype; '
                'it is not a certified emergency service. In an emergency call 112. '
                'Sealing shows that a file was not changed after upload; it does not prove the recording is lawful or genuine.'
              : 'Sidora, SOS başlattığınızda kısa ses kaydı alır. Kayıt Sidora sunucusuna yüklenir, SHA-256 hash zinciriyle '
                'mühürlenir ve analiz edilir (konuşmayı yazıya çevirme ve metin sınıflandırma). '
                'Konumunuz yalnızca yardım istediğinizde, kendi kayıtlı kişilerinize gidecek mesajı hazırlamak için kullanılır. '
                'Veriler satılmaz ve üçüncü kişilerle paylaşılmaz. Bu, bir üniversite bitirme projesi prototipidir; '
                'sertifikalı bir acil durum hizmeti değildir. Acil durumda 112\'yi arayın. '
                'Mühür, dosyanın yüklendikten sonra değişmediğini gösterir; kaydın hukuka uygunluğunu veya gerçekliğini kanıtlamaz.'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: Text(isEn ? 'Decline' : 'Kabul etmiyorum'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: Text(isEn ? 'I consent' : 'Kabul ediyorum'),
          ),
        ],
      ),
    );
    await rizaKaydet(kabul == true);
  }

  @override
  Widget build(BuildContext context) {
    final bool isEn = AppSettings.isEnglish;

    final List<Widget> sayfalar = [
      const SosPage(),
      const ContactsPage(),
      const KonumPage(),
      SealPage(yenile: _muhurYenile),
      const GuidePage(),
    ];

    return Scaffold(
      key: ValueKey('${AppSettings.isEnglish}_${AppSettings.isDarkMode}_${AppSettings.serverUrl}'),
      appBar: PreferredSize(
        preferredSize: const Size.fromHeight(40),
        child: AppBar(
          backgroundColor: Colors.transparent,
          elevation: 0,
          actions: [
            IconButton(
              tooltip: isEn ? 'Server URL' : 'Sunucu Adresi',
              icon: const Icon(Icons.dns_outlined, size: 18),
              onPressed: _sunucuAyariAc,
            ),
            TextButton(
              onPressed: () {
                setState(() => AppSettings.isEnglish = !AppSettings.isEnglish);
                widget.onThemeChanged();
              },
              child: Text(isEn ? 'TR' : 'EN',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
            ),
            IconButton(
              icon: Icon(AppSettings.isDarkMode ? Icons.light_mode : Icons.dark_mode, size: 18),
              onPressed: () {
                setState(() => AppSettings.isDarkMode = !AppSettings.isDarkMode);
                widget.onThemeChanged();
              },
            ),
            const SizedBox(width: 8),
          ],
        ),
      ),
      body: IndexedStack(index: _seciliIndeks, children: sayfalar),
      bottomNavigationBar: Container(
        decoration: BoxDecoration(
          border: Border(top: BorderSide(color: Colors.grey.withOpacity(0.1), width: 1)),
        ),
        child: BottomNavigationBar(
          currentIndex: _seciliIndeks,
          onTap: (index) => setState(() {
            _seciliIndeks = index;
            if (index == 3) _muhurYenile++;
          }),
          type: BottomNavigationBarType.fixed,
          selectedItemColor: const Color(0xFF2E8B57),
          unselectedItemColor: Colors.grey,
          selectedFontSize: 10,
          unselectedFontSize: 10,
          elevation: 0,
          items: [
            BottomNavigationBarItem(
                icon: const Icon(Icons.shield_outlined, size: 18), label: isEn ? 'Shield' : 'Kalkan'),
            BottomNavigationBarItem(
                icon: const Icon(Icons.people_outline, size: 18), label: isEn ? 'Contacts' : 'Kişiler'),
            BottomNavigationBarItem(
                icon: const Icon(Icons.near_me_outlined, size: 18), label: isEn ? 'Location' : 'Konum'),
            BottomNavigationBarItem(
                icon: const Icon(Icons.fingerprint, size: 18), label: isEn ? 'Seal' : 'Mühür'),
            BottomNavigationBarItem(
                icon: const Icon(Icons.menu_book_outlined, size: 18), label: isEn ? 'Guide' : 'Rehber'),
          ],
        ),
      ),
    );
  }
}

class SealPage extends StatefulWidget {
  final int yenile;
  const SealPage({super.key, this.yenile = 0});

  @override
  State<SealPage> createState() => _SealPageState();
}

class _SealPageState extends State<SealPage> {
  List<dynamic> _olaylar = [];
  bool _yukleniyor = true;
  Set<int> _bozulanIdler = {}; // /verify'ın bulduğu TÜM bozuk kayıtlar
  String? _hata;

  @override
  void initState() {
    super.initState();
    _olaylariGetir();
  }

  @override
  void didUpdateWidget(covariant SealPage eski) {
    super.didUpdateWidget(eski);
    if (eski.yenile != widget.yenile) _olaylariGetir();
  }

  Future<void> _olaylariGetir() async {
    final bool isEn = AppSettings.isEnglish;
    final String baseUrl = AppSettings.serverUrl;
    try {
      final response = await http.get(Uri.parse('$baseUrl/events')).timeout(const Duration(seconds: 10));
      final verifyResponse = await http.get(Uri.parse('$baseUrl/verify')).timeout(const Duration(seconds: 20));
      final bozuk = <int>{};
      if (verifyResponse.statusCode == 200) {
        final v = jsonDecode(verifyResponse.body);
        if (v['gecerli'] == false) {
          for (final id in (v['bozulan_idler'] as List<dynamic>? ?? [])) {
            bozuk.add(id as int);
          }
        }
      }
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        if (!mounted) return;
        setState(() {
          _olaylar = data['olaylar'];
          _bozulanIdler = bozuk;
          _hata = null;
        });
      }
    } catch (e) {
      debugPrint('Mühür hatası: $e');
      if (mounted) {
        setState(() => _hata = isEn ? 'Could not reach the server.' : 'Sunucuya ulaşılamadı.');
      }
    } finally {
      if (mounted) setState(() => _yukleniyor = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bool isEn = AppSettings.isEnglish;
    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        title: Text(
          isEn ? 'FORENSIC EVIDENCE SEAL' : 'ADLİ KANIT MÜHÜRÜ',
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 1.5),
        ),
        centerTitle: true,
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh, size: 18),
            onPressed: () {
              setState(() => _yukleniyor = true);
              _olaylariGetir();
            },
          )
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 440),
          child: _yukleniyor
              ? const Center(child: CircularProgressIndicator())
              : (_hata != null && _olaylar.isEmpty)
                  ? Center(child: Text(_hata!, style: const TextStyle(fontSize: 12, color: Colors.red)))
                  : _olaylar.isEmpty
                      ? Center(
                          child: Text(
                            isEn ? 'No sealed forensic records yet.' : 'Henüz mühürlü kayıt yok.',
                            style: const TextStyle(fontSize: 12),
                          ),
                        )
                      : ListView.builder(
                          itemCount: _olaylar.length,
                          padding: const EdgeInsets.all(16),
                          itemBuilder: (context, index) {
                            final olay = _olaylar[index];
                            final int olayId = olay['id'];
                            final bool saglam = !_bozulanIdler.contains(olayId);
                            final analiz = olay['analiz'];
                            final String metin = analiz != null ? ((analiz['transcription'] as String?) ?? '') : '';
                            final bool? acil = analiz != null ? (analiz['is_emergency'] == true) : null;
                            return Container(
                              margin: const EdgeInsets.only(bottom: 10),
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(
                                  color: saglam ? Colors.green.withOpacity(0.3) : Colors.red.withOpacity(0.5),
                                ),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                    children: [
                                      Row(children: [
                                        Icon(saglam ? Icons.verified : Icons.gpp_bad,
                                            size: 14, color: saglam ? Colors.green : Colors.red),
                                        const SizedBox(width: 6),
                                        Text('${isEn ? "Event" : "Olay"} #$olayId',
                                            style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                                      ]),
                                      Text(olay['tarih'] ?? '', style: const TextStyle(fontSize: 9)),
                                    ],
                                  ),
                                  const SizedBox(height: 6),
                                  Text('${isEn ? "File" : "Dosya"}: ${olay['dosya_adi']}',
                                      style: const TextStyle(fontSize: 10)),
                                  if (!saglam)
                                    Text(isEn ? 'Integrity check FAILED' : 'Bütünlük doğrulaması BAŞARISIZ',
                                        style: const TextStyle(fontSize: 10, color: Colors.red, fontWeight: FontWeight.bold)),
                                  if (analiz != null) ...[
                                    const SizedBox(height: 4),
                                    Text(
                                      '${acil == true ? (isEn ? "Possible emergency" : "Olası acil") : (isEn ? "No emergency" : "Acil değil")}'
                                      '${metin.isNotEmpty ? ' • "$metin"' : ''}',
                                      style: TextStyle(fontSize: 10, color: acil == true ? Colors.red : Colors.grey),
                                    ),
                                  ],
                                ],
                              ),
                            );
                          },
                        ),
        ),
      ),
    );
  }
}
