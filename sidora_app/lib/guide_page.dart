// ignore_for_file: deprecated_member_use
import 'config.dart';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'dart:convert';

class GuidePage extends StatefulWidget {
  const GuidePage({super.key});

  @override
  State<GuidePage> createState() => _GuidePageState();
}

class _GuidePageState extends State<GuidePage> {
  final TextEditingController _controller = TextEditingController();
  bool _yukleniyor = false;
  String _cevap = '';
  List<dynamic> _kaynaklar = [];
  bool _guvenli = true;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _soruGonder() async {
    final soruMetni = _controller.text.trim();
    if (soruMetni.isEmpty) return;

    setState(() {
      _yukleniyor = true;
      _cevap = '';
      _kaynaklar = [];
    });

    try {
      final response = await http.post(
        Uri.parse('$kSunucuUrl/ask'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'soru': soruMetni}),
      ).timeout(const Duration(seconds: 15));
      if (!mounted) return;

      if (response.statusCode == 200) {
        final data = jsonDecode(utf8.decode(response.bodyBytes));
        setState(() {
          _cevap = data['cevap'] ?? '';
          _kaynaklar = data['kaynaklar'] ?? [];
          _guvenli = data['guvenli'] ?? true;
        });
      } else {
        setState(() {
          _cevap = AppSettings.isEnglish 
              ? 'An error occurred while connecting to the server.' 
              : 'Sunucuyla bağlantı kurulurken bir hata oluştu.';
        });
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _cevap = AppSettings.isEnglish 
            ? 'Connection failed: $e' 
            : 'Bağlantı hatası: $e';
      });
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
          isEn ? 'SIDORA GUIDE' : 'SİDORA REHBER',
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 1.5),
        ),
        centerTitle: true,
      ),
      body: Padding(
        padding: const EdgeInsets.all(16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              isEn 
                ? 'Ask official safety resources, protection laws, and emergency guidelines.' 
                : 'Resmi güvenlik kaynakları, koruma kanunları ve acil durum rehberleri hakkında soru sorun.',
              style: TextStyle(
                fontSize: 12, 
                color: AppSettings.isDarkMode ? Colors.white70 : Colors.black87,
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _controller,
                    style: const TextStyle(fontSize: 13),
                    decoration: InputDecoration(
                      hintText: isEn ? 'e.g., How to get a protection order?' : 'Örn: Koruma kararı nasıl alırım?',
                      hintStyle: const TextStyle(fontSize: 12),
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                      contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                ElevatedButton(
                  onPressed: _yukleniyor ? null : _soruGonder,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF0D3B2E),
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                  ),
                  child: Text(isEn ? 'Ask' : 'Sor', style: const TextStyle(fontWeight: FontWeight.bold)),
                ),
              ],
            ),
            const SizedBox(height: 20),
            if (_yukleniyor)
              const Center(child: CircularProgressIndicator())
            else if (_cevap.isNotEmpty)
              Expanded(
                child: SingleChildScrollView(
                  child: Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: _guvenli 
                          ? (AppSettings.isDarkMode ? Colors.white10 : Colors.grey.withOpacity(0.08))
                          : Colors.red.withOpacity(0.1),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: _guvenli ? Colors.green.withOpacity(0.3) : Colors.red.withOpacity(0.5),
                      ),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          isEn ? 'Official Guidance:' : 'Resmi Rehber Yanıtı:',
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 8),
                        Text(_cevap, style: const TextStyle(fontSize: 12)),
                        if (_kaynaklar.isNotEmpty) ...[
                          const SizedBox(height: 10),
                          Text(isEn ? 'Sources:' : 'Kaynaklar:',
                              style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                          for (final k in _kaynaklar)
                            Text('• ${k['kaynak']}', style: const TextStyle(fontSize: 10)),
                        ],
                      ],
                    ),
                  ),
                ),
              )
            else
              const Spacer(),
          ],
        ),
      ),
    );
  }
}