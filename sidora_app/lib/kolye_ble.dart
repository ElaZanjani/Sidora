import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter_blue_plus/flutter_blue_plus.dart';

/// Kolye ile Bluetooth LE bağlantısı.
/// Kolye "Sidora-Kolye" adıyla reklam verir; bu sınıf onu bulur, bağlanır ve
/// "sos:0.00" / "dusme:4.15" biçimindeki olay mesajlarını [olaylar] akışına verir.
/// Bağlantı koparsa otomatik olarak yeniden arar.
class KolyeBle {
  KolyeBle._();
  static final KolyeBle instance = KolyeBle._();

  static final Guid servisUuid = Guid('6e400001-b5a3-f393-e0a9-e50e24dcca9e');
  static final Guid olayUuid = Guid('6e400003-b5a3-f393-e0a9-e50e24dcca9e');

  final ValueNotifier<String> durum = ValueNotifier<String>('aranıyor...');
  final StreamController<String> _olaylar = StreamController<String>.broadcast();
  Stream<String> get olaylar => _olaylar.stream;

  bool _calisiyor = false;

  void baslat() {
    if (_calisiyor) return;
    _calisiyor = true;
    _dongu();
  }

  void durdur() {
    _calisiyor = false;
  }

  Future<void> _dongu() async {

    while (_calisiyor) {
      try {
        final bt = await FlutterBluePlus.adapterState.first.timeout(
          const Duration(seconds: 3),
          onTimeout: () => BluetoothAdapterState.unknown,
        );
        if (bt != BluetoothAdapterState.on) {
          durum.value = 'Bluetooth kapalı';
          await Future.delayed(const Duration(seconds: 3));
          continue;
        }
        durum.value = 'aranıyor...';
        BluetoothDevice? bulunan;
        final sub = FlutterBluePlus.scanResults.listen((liste) {
          if (liste.isNotEmpty) bulunan = liste.last.device;
        });
        try {
          await FlutterBluePlus.stopScan();
        } catch (_) {}
        await FlutterBluePlus.startScan(
          withNames: ['Sidora-Kolye'],
          timeout: const Duration(seconds: 8),
        );
        await FlutterBluePlus.isScanning.where((x) => x == false).first;
        await sub.cancel();
        final cihaz = bulunan;
        if (cihaz == null) {
          await Future.delayed(const Duration(seconds: 2));
          continue;
        }
        await _baglan(cihaz);
      } catch (e) {

        debugPrint('BLE hata: $e');
        durum.value = 'hata: $e';
        await Future.delayed(const Duration(seconds: 3));
      }
    }
  }

  Future<void> _baglan(BluetoothDevice cihaz) async {
    durum.value = 'bağlanılıyor...';
    final koptu = Completer<void>();
    bool bagliOldu = false;
    final baglantiSub = cihaz.connectionState.listen((s) {
      if (s == BluetoothConnectionState.connected) bagliOldu = true;
      if (s == BluetoothConnectionState.disconnected &&
          bagliOldu &&
          !koptu.isCompleted) {
        koptu.complete();
      }
    });
    StreamSubscription<List<int>>? bildirimSub;
    try {
      await cihaz.connect(
          timeout: const Duration(seconds: 15), autoConnect: false);
      final servisler = await cihaz.discoverServices();
      BluetoothCharacteristic? olay;
      for (final s in servisler) {
        if (s.uuid == servisUuid) {
          for (final c in s.characteristics) {
            if (c.uuid == olayUuid) olay = c;
          }
        }
      }

      if (olay == null) {
        durum.value = 'kolye servisi bulunamadı';
        await cihaz.disconnect();
        return;
      }
      await olay.setNotifyValue(true);
      bildirimSub = olay.onValueReceived.listen((v) {
        final mesaj = String.fromCharCodes(v);
        debugPrint('BLE olay: $mesaj');
        _olaylar.add(mesaj);
      });
      durum.value = 'bağlı';
      await koptu.future;
      durum.value = 'bağlantı koptu, yeniden aranıyor...';
    } finally {
      await bildirimSub?.cancel();
      await baglantiSub.cancel();
      try {
        await cihaz.disconnect();
      } catch (_) {}
    }
  }
}