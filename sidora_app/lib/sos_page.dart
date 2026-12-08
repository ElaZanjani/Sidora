// ignore_for_file: deprecated_member_use, unused_field
import 'config.dart';
import 'dart:async';
import 'package:flutter/material.dart';
import 'package:record/record.dart';
import 'package:path_provider/path_provider.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';
import 'yardimcilar.dart';
import 'kolye_ble.dart';

class SosPage extends StatefulWidget {
  const SosPage({super.key});

  @override
  State<SosPage> createState() => _SosPageState();
}

class _SosPageState extends State<SosPage> {
  Timer? _timer;
  int _kalan = 0;
  bool _gonderildi = false;

  final AudioRecorder _audioRecorder = AudioRecorder();
  bool _kayitEdiliyor = false;
  String? _sonKayitYolu;
  bool _yukleniyor = false;
  String? _sonHash;
  String? _hata; // kullanıcıya gösterilen hata (izin yok, sunucuya ulaşılamadı vb.)
  String? _sonYuklenecekYol; // başarısız yüklemeyi tekrar denemek için
  bool? _acil; // sunucunun ses analizi sonucu (true = acil durum olabilir)
  String? _metin; // Whisper'ın duyduğu metin (şeffaflık için gösterilir)
  double? _metinP; // metin sınıflayıcının tehlike olasılığı
  String? _akustikYontem;
  bool _alarmAcik = false; // teyit gelmedi / yardım istendi: 112 düğmesi gösterilir
  String? _bildirimDurumu; // yakınlara mesaj durumu

  StreamSubscription<String>? _bleSub;
  DateTime? _sonBleOlay;
  bool _bleDiyalogAcik = false;

  @override
  void initState() {
    super.initState();
    KolyeBle.instance.baslat();
    _bleSub = KolyeBle.instance.olaylar.listen(_bleOlayGeldi);
  }

  // Kolyeden BLE ile "sos" veya "dusme" gelince doğrudan "İyi misin?" sorulur (sessiz düşmede de çalışır).
  Future<void> _bleOlayGeldi(String m) async {
    if (!mounted || _bleDiyalogAcik) return;
    final tip = m.split(':').first;
    if (tip != 'sos' && tip != 'dusme') return;
    final simdi = DateTime.now();
    if (_sonBleOlay != null && simdi.difference(_sonBleOlay!).inSeconds < 20) return;
    _sonBleOlay = simdi;
    setState(() {
      _alarmAcik = false;
      _bildirimDurumu = null;
    });
    _bleDiyalogAcik = true;
    try {
      await _iyiMisinSor();
    } finally {
      _bleDiyalogAcik = false;
    }
  }

  @override
  void dispose() {
    _bleSub?.cancel();
    _timer?.cancel();
    _audioRecorder.dispose();
    super.dispose();
  }

  void _sosBaslat() {
    setState(() {
      _kalan = 3;
      _gonderildi = false;
      _sonHash = null; // Yeni tetiklemede önceki hash temizlenir
      _hata = null;
      _acil = null;
      _metin = null;
      _metinP = null;
      _alarmAcik = false;
      _bildirimDurumu = null;
    });

    _timer?.cancel();
    _timer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (_kalan > 1) {
        setState(() => _kalan--);
      } else {
        timer.cancel();
        setState(() {
          _kalan = 0;
          _gonderildi = true;
        });
        _kayitBaslatAndYukle();
      }
    });
  }

  void _iptalEt() {
    _timer?.cancel();
    setState(() {
      _kalan = 0;
      _gonderildi = false;
      _sonHash = null;
      _hata = null;
    });
  }

  Future<void> _kayitBaslatAndYukle() async {
    final bool isEn = AppSettings.isEnglish;
    try {
      if (!await rizaVarMi()) {
        if (!mounted) return;
        setState(() => _hata = isEn
            ? 'Consent is required before recording. Restart the app and accept.'
            : 'Kayıttan önce rıza gerekli. Uygulamayı yeniden açıp kabul edin.');
        return;
      }
      if (!await _audioRecorder.hasPermission()) {
        if (!mounted) return;
        setState(() => _hata = isEn
            ? 'Microphone permission denied. Enable it in phone settings.'
            : 'Mikrofon izni verilmedi. Telefon ayarlarından izin verin.');
        return;
      }
      final dir = await getTemporaryDirectory();
      final filePath = '${dir.path}/sos_kayit_${DateTime.now().millisecondsSinceEpoch}.m4a';

      await _audioRecorder.start(
        const RecordConfig(encoder: AudioEncoder.aacLc),
        path: filePath,
      );
      if (!mounted) return;
      setState(() {
        _kayitEdiliyor = true;
        _sonKayitYolu = filePath;
      });

      await Future.delayed(const Duration(seconds: 3));

      final path = await _audioRecorder.stop();
      if (!mounted) return;
      setState(() => _kayitEdiliyor = false);

      if (path != null) {
        _sonYuklenecekYol = path;
        await _sunucuyaYukle(path);
      } else {
        setState(() => _hata = isEn ? 'Recording failed.' : 'Kayıt alınamadı.');
      }
    } catch (e) {
      debugPrint('Kayıt hatası: $e');
      if (!mounted) return;
      setState(() {
        _kayitEdiliyor = false;
        _hata = isEn ? 'Recording error: $e' : 'Kayıt hatası: $e';
      });
    }
  }

  Future<void> _sunucuyaYukle(String filePath) async {
    final bool isEn = AppSettings.isEnglish;
    if (mounted) setState(() { _yukleniyor = true; _hata = null; });
    try {
      var request = http.MultipartRequest('POST', Uri.parse('${AppSettings.serverUrl}/upload'));
      request.files.add(await http.MultipartFile.fromPath('file', filePath));
      var streamedResponse = await request.send().timeout(const Duration(seconds: 20));
      var response = await http.Response.fromStream(streamedResponse);

      if (!mounted) return;
      if (response.statusCode == 200) {
        var data = jsonDecode(response.body);
        final analiz = data['ai_analiz'];
        setState(() {
          _sonHash = data['dosya_hash'];
          _acil = analiz != null ? (analiz['is_emergency'] == true) : null;
          _metin = analiz != null ? (analiz['transcription'] as String?) : null;
          _metinP = analiz != null ? (analiz['tehlike_olasiligi_metin'] as num?)?.toDouble() : null;
          _akustikYontem = analiz != null ? (analiz['akustik_yontem'] as String?) : null;
        });
        if (mounted) setState(() => _yukleniyor = false);
        if (_acil == true) {
          await _iyiMisinSor();
        }
      } else {
        setState(() => _hata = isEn
            ? 'Server rejected the upload (${response.statusCode}).'
            : 'Sunucu yüklemeyi kabul etmedi (${response.statusCode}).');
      }
    } catch (e) {
      debugPrint('Sunucu yükleme hatası: $e');
      if (mounted) {
        setState(() => _hata = isEn
            ? 'Could not reach the server. Check Wi-Fi / server address.'
            : 'Sunucuya ulaşılamadı. Wi-Fi ve sunucu adresini kontrol edin.');
      }
    } finally {
      if (mounted) setState(() => _yukleniyor = false);
    }
  }

  // --- Kademeli teyit: "İyi misin?" (belge 13.1, kademe 2-3) ---
  Future<void> _iyiMisinSor() async {
    if (!mounted) return;
    final bool? iyi = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => const _IyiMisinDialog(saniye: 60),
    );
    if (!mounted) return;
    if (iyi == true) {
      setState(() => _bildirimDurumu = AppSettings.isEnglish
          ? 'Confirmed safe. No message sent.'
          : 'İyi olduğunuz teyit edildi. Mesaj gönderilmedi.');
      return;
    }
    // iyi == false: "yardım" dendi ya da 60 sn yanıt yok
    setState(() => _alarmAcik = true);
    await _yakinlaraBildir();
  }

  Future<void> _yakinlaraBildir() async {
    final bool isEn = AppSettings.isEnglish;
    final kisiler = await kisileriOku();
    final numaralar = kisiler.map((k) => k['telefon'] ?? '').where((n) => n.trim().isNotEmpty).toList();
    if (numaralar.isEmpty) {
      if (!mounted) return;
      setState(() => _bildirimDurumu = isEn
          ? 'No saved contacts. Add one in the Contacts tab, or call 112.'
          : 'Kayıtlı kişi yok. Kişiler sekmesinden ekleyin ya da 112\'yi arayın.');
      return;
    }
    final p = await konumAl();
    final konumMetni = p != null
        ? (isEn ? 'My location: ' : 'Konumum: ') + konumLinki(p)
        : (isEn ? 'Location unavailable.' : 'Konum alınamadı.');
    final mesaj = isEn
        ? 'SIDORA ALERT: I may need help. $konumMetni'
        : 'SIDORA UYARI: Yardıma ihtiyacım olabilir. $konumMetni';
    final ok = await smsAc(numaralar, mesaj);
    if (!mounted) return;
    setState(() => _bildirimDurumu = ok
        ? (isEn ? 'Message ready for ${numaralar.length} contact(s). Press send in the SMS app.'
                : '${numaralar.length} kişi için mesaj hazır. SMS uygulamasında gönder tuşuna basın.')
        : (isEn ? 'Could not open the SMS app.' : 'SMS uygulaması açılamadı.'));
  }

  @override
  Widget build(BuildContext context) {
    final bool isEn = AppSettings.isEnglish;

    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        title: Text(
          isEn ? 'SIDORA SECURITY' : 'SİDORA GÜVENLİK',
          style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, letterSpacing: 2),
        ),
        centerTitle: true,
      ),
      body: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  decoration: BoxDecoration(
                    color: AppSettings.isDarkMode 
                        ? Colors.white10 
                        : const Color(0xFF0D3B2E).withOpacity(0.08),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    isEn ? 'Demo • Manual Trigger' : 'Demo • Manuel Tetikleme',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                  ),
                ),
                GestureDetector(
                  onTap: _kalan > 0 ? _iptalEt : _sosBaslat,
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    width: 75,
                    height: 75,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: _kalan > 0
                          ? Colors.amber.shade700
                          : (_gonderildi 
                              ? (_sonHash != null ? Colors.green.shade700 : (_hata != null ? Colors.red.shade700 : Colors.orange.shade800)) 
                              : const Color(0xFF0D3B2E)),
                      boxShadow: [
                        BoxShadow(
                          color: const Color(0xFF0D3B2E).withOpacity(0.2),
                          blurRadius: 10,
                          spreadRadius: 2,
                        ),
                      ],
                    ),
                    child: Center(
                      child: _kalan > 0
                          ? Text('$_kalan', style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Colors.white))
                          : Text(
                              _gonderildi ? (_sonHash != null ? (isEn ? 'SEALED' : 'MÜHÜR') : (_hata != null ? '!' : '...')) : 'SOS',
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.white, letterSpacing: 1),
                            ),
                    ),
                  ),
                ),
              ],
            ),

            ValueListenableBuilder<String>(
              valueListenable: KolyeBle.instance.durum,
              builder: (_, d, _) => Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Text(
                  (AppSettings.isEnglish ? 'Necklace: ' : 'Kolye: ') + d,
                  style: const TextStyle(fontSize: 11),
                ),
              ),
            ),

            const Spacer(),

            Center(
              child: Column(
                children: [
                  Icon(
                    Icons.lock_outline, 
                    size: 48, 
                    color: AppSettings.isDarkMode ? Colors.white54 : const Color(0xFF0D3B2E).withOpacity(0.4),
                  ),
                  const SizedBox(height: 16),
                  Text(
                    isEn ? 'Sealed Forensic Evidence Architecture' : 'Mühürlü Adli Kanıt Mimarisi',
                    style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    isEn 
                      ? 'Audio recording is sealed to the server upon button press.' 
                      : 'Butona basılınca ses kaydı sunucuya mühürlenir.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: 12, 
                      color: AppSettings.isDarkMode ? Colors.white38 : const Color(0xFF7A8D85),
                    ),
                  ),
                ],
              ),
            ),

            const Spacer(),

            if (_yukleniyor) ...[
              const Center(child: CircularProgressIndicator()),
              const SizedBox(height: 16),
            ],

            if (_hata != null) ...[
              Container(
                padding: const EdgeInsets.all(12),
                margin: const EdgeInsets.only(bottom: 8),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.red.withOpacity(0.5)),
                ),
                child: Row(
                  children: [
                    Expanded(child: Text(_hata!, style: const TextStyle(fontSize: 11, color: Colors.red))),
                    if (_sonYuklenecekYol != null)
                      TextButton(
                        onPressed: _yukleniyor ? null : () => _sunucuyaYukle(_sonYuklenecekYol!),
                        child: Text(isEn ? 'Retry' : 'Tekrar dene'),
                      ),
                  ],
                ),
              ),
            ],

            if (_sonHash != null) ...[
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.green.withOpacity(0.3)),
                ),
                child: Text(
                  '${isEn ? "Evidence Hash" : "Kanıt Hash"}: ${_sonHash!.length > 24 ? _sonHash!.substring(0, 24) : _sonHash!}...',
                  style: const TextStyle(fontSize: 10, fontFamily: 'monospace', color: Colors.green),
                ),
              ),
              if (_acil != null) ...[
                const SizedBox(height: 8),
                Text(
                  _acil!
                      ? (isEn ? 'Analysis: possible emergency detected' : 'Analiz: olası acil durum algılandı')
                      : (isEn ? 'Analysis: no emergency detected' : 'Analiz: acil durum algılanmadı'),
                  style: TextStyle(fontSize: 11, color: _acil! ? Colors.red : Colors.green),
                ),
                if (_metin != null) ...[
                  const SizedBox(height: 4),
                  Text(
                    '${isEn ? "Heard" : "Duyulan"}: "${_metin!.isEmpty ? (isEn ? "(no speech)" : "(konuşma yok)") : _metin!}"'
                    '${_metinP != null ? "  •  p=${_metinP!.toStringAsFixed(2)}" : ""}',
                    style: const TextStyle(fontSize: 10),
                  ),
                ],
                if (_akustikYontem != null)
                  Text('${isEn ? "Acoustic" : "Akustik"}: $_akustikYontem', style: const TextStyle(fontSize: 9)),
              ],
            ],
            if (_bildirimDurumu != null) ...[
              const SizedBox(height: 8),
              Text(_bildirimDurumu!, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600)),
            ],
            if (_alarmAcik) ...[
              const SizedBox(height: 8),
              FilledButton.icon(
                style: FilledButton.styleFrom(backgroundColor: Colors.red.shade700),
                onPressed: () => telefonAc('112'),
                icon: const Icon(Icons.call, size: 18),
                label: Text(isEn ? 'Call 112' : '112\'yi ara'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// "İyi misin?" penceresi: 60 sn sayar. true = iyiyim, false = yardım istendi / yanıt yok.
class _IyiMisinDialog extends StatefulWidget {
  final int saniye;
  const _IyiMisinDialog({required this.saniye});
  @override
  State<_IyiMisinDialog> createState() => _IyiMisinDialogState();
}

class _IyiMisinDialogState extends State<_IyiMisinDialog> {
  late int _kalan;
  Timer? _t;

  @override
  void initState() {
    super.initState();
    _kalan = widget.saniye;
    _t = Timer.periodic(const Duration(seconds: 1), (t) {
      if (_kalan <= 1) {
        t.cancel();
        if (mounted) Navigator.of(context).pop(false);
      } else {
        setState(() => _kalan--);
      }
    });
  }

  @override
  void dispose() {
    _t?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final bool isEn = AppSettings.isEnglish;
    return AlertDialog(
      title: Text(isEn ? 'Are you okay?' : 'İyi misin?'),
      content: Text(isEn
          ? 'A possible emergency was detected. If you do not answer in $_kalan s, your contacts will be notified with your location.'
          : 'Olası bir acil durum algılandı. $_kalan sn içinde yanıt vermezsen yakınlarına konumunla birlikte haber verilecek.'),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(false),
          child: Text(isEn ? 'I need help' : 'Yardım lazım', style: const TextStyle(color: Colors.red)),
        ),
        FilledButton(
          onPressed: () => Navigator.of(context).pop(true),
          child: Text(isEn ? "I'm okay" : 'İyiyim'),
        ),
      ],
    );
  }
}
