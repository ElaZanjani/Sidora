import numpy as np
import librosa
print('Librosa ve ses işleme kütüphaneleri hazır!')
# Örnek bir MFCC matrisi testi
dummy_audio = np.random.randn(16000)
mfccs = librosa.feature.mfcc(y=dummy_audio, sr=16000, n_mfcc=13)
print('Örnek MFCC Şekli:', mfccs.shape)
print('--- MFCC ÖZNİTELİK TESTİ BAŞARILI ---')