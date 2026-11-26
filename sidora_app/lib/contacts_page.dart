// ignore_for_file: deprecated_member_use
import 'config.dart';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

class ContactsPage extends StatefulWidget {
  const ContactsPage({super.key});

  @override
  State<ContactsPage> createState() => _ContactsPageState();
}

class _ContactsPageState extends State<ContactsPage> {
  List<Map<String, String>> _kisiler = [];
  bool _yukleniyor = true;

  @override
  void initState() {
    super.initState();
    _kisileriYukle();
  }

  Future<void> _kisileriYukle() async {
    final prefs = await SharedPreferences.getInstance();
    final String? kisilerString = prefs.getString('sidora_kisiler');

    if (kisilerString != null) {
      final List<dynamic> decoded = jsonDecode(kisilerString);
      setState(() {
        _kisiler = decoded.map((item) => Map<String, String>.from(item)).toList();
        _yukleniyor = false;
      });
    } else {
      setState(() {
        _kisiler = [];
        _yukleniyor = false;
      });
    }
  }

  Future<void> _kisileriKaydet() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('sidora_kisiler', jsonEncode(_kisiler));
  }

  void _kisiEkleDialog() {
    final bool isEn = AppSettings.isEnglish;
    final isimController = TextEditingController();
    final telController = TextEditingController();

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: Text(
          isEn ? 'Emergency Contact' : 'Acil Durum Kişisi',
          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: isimController,
              style: const TextStyle(fontSize: 14),
              decoration: InputDecoration(
                labelText: isEn ? 'Name / Relation' : 'Kişi / Yakınlık',
                labelStyle: const TextStyle(fontSize: 12),
                isDense: true,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: telController,
              keyboardType: TextInputType.phone,
              style: const TextStyle(fontSize: 14),
              decoration: InputDecoration(
                labelText: isEn ? 'Phone Number' : 'Telefon Numarası',
                labelStyle: const TextStyle(fontSize: 12),
                isDense: true,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: Text(isEn ? 'Cancel' : 'Vazgeç', style: const TextStyle(fontSize: 13)),
          ),
          FilledButton(
            style: FilledButton.styleFrom(
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            ),
            onPressed: () {
              if (isimController.text.isNotEmpty && telController.text.isNotEmpty) {
                setState(() {
                  _kisiler.add({
                    'isim': isimController.text,
                    'telefon': telController.text,
                    'oncelik': '${_kisiler.length + 1}',
                  });
                });
                _kisileriKaydet();
                Navigator.pop(ctx);
              }
            },
            child: Text(isEn ? 'Add' : 'Ekle', style: const TextStyle(fontSize: 13)),
          ),
        ],
      ),
    );
  }

  void _kisiSil(int index) {
    setState(() {
      _kisiler.removeAt(index);
      for (int i = 0; i < _kisiler.length; i++) {
        _kisiler[i]['oncelik'] = '${i + 1}';
      }
    });
    _kisileriKaydet();
  }

  @override
  Widget build(BuildContext context) {
    final bool isEn = AppSettings.isEnglish;

    return Scaffold(
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        title: Text(
          isEn ? 'SECURITY DIRECTORY' : 'GÜVENLİK REHBERİ',
          style: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w700,
            letterSpacing: 2,
          ),
        ),
        centerTitle: true,
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 440),
          child: Column(
            children: [
              Container(
                margin: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: Colors.grey.withOpacity(0.2)),
                ),
                child: Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(6),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Icon(Icons.lock_clock_outlined, size: 16),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        isEn 
                          ? 'Emergency contacts are stored here. Notification delivery is at demo stage.' 
                          : 'Acil durum kişileri burada saklanır. Bildirim gönderimi demo aşamasındadır.',
                        style: const TextStyle(fontSize: 11, height: 1.3),
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: _yukleniyor
                    ? const Center(child: CircularProgressIndicator())
                    : _kisiler.isEmpty
                        ? Center(
                            child: Text(
                              isEn ? 'No saved contacts found' : 'Kayıtlı kişi bulunmuyor',
                              style: const TextStyle(fontSize: 12),
                            ),
                          )
                        : ListView.builder(
                            itemCount: _kisiler.length,
                            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 6),
                            itemBuilder: (context, index) {
                              final kisi = _kisiler[index];
                              final String degreeText = isEn ? 'Tier ${kisi['oncelik']}' : '${kisi['oncelik']}. Derece';

                              return Container(
                                margin: const EdgeInsets.only(bottom: 8),
                                decoration: BoxDecoration(
                                  borderRadius: BorderRadius.circular(14),
                                  border: Border.all(color: Colors.grey.withOpacity(0.2)),
                                ),
                                child: ListTile(
                                  contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 2),
                                  leading: Container(
                                    width: 34,
                                    height: 34,
                                    decoration: BoxDecoration(
                                      borderRadius: BorderRadius.circular(10),
                                    ),
                                    child: const Icon(Icons.person_outline, size: 18),
                                  ),
                                  title: Text(
                                    kisi['isim']!,
                                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                                  ),
                                  subtitle: Text(
                                    kisi['telefon']!,
                                    style: const TextStyle(fontSize: 11),
                                  ),
                                  trailing: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                        decoration: BoxDecoration(
                                          borderRadius: BorderRadius.circular(8),
                                          border: Border.all(color: Colors.amber.withOpacity(0.5)),
                                        ),
                                        child: Text(
                                          degreeText,
                                          style: const TextStyle(fontSize: 9.5, fontWeight: FontWeight.w600),
                                        ),
                                      ),
                                      const SizedBox(width: 4),
                                      IconButton(
                                        icon: const Icon(Icons.delete_outline, size: 17),
                                        onPressed: () => _kisiSil(index),
                                      ),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
              ),
            ],
          ),
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _kisiEkleDialog,
        elevation: 2,
        icon: const Icon(Icons.add, size: 16),
        label: Text(
          isEn ? 'Add Contact' : 'Kişi Ekle',
          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, letterSpacing: 0.5),
        ),
      ),
    );
  }
}