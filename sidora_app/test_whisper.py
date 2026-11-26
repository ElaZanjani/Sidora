import whisper
import numpy as np

print('Model yükleniyor...')
model = whisper.load_model('base')

print('Sentetik test sesi üretiliyor (1 saniyelik sinüs dalgası)...')
sample_rate = 16000
# 1 saniyelik 440 Hz ses sinyali olusturuyoruz
t = np.linspace(0, 1.0, sample_rate, endpoint=False)
audio_data = (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)

print('Transkripsiyon testi başlatılıyor...')
result = model.transcribe(audio_data, language='tr')

print('--- TEST BAŞARILI ---')
print('Algılanan Metin:', result['text'])