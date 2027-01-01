package com.friday.alici;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

/**
 * Stores the receiver's GitHub bearer token encrypted with a non-exportable
 * AES-GCM key held by Android Keystore. Legacy plaintext tokens are migrated
 * atomically on first read and removed from the preferences file.
 */
final class ReceiverTokenStore {
    private static final Object LOCK = new Object();
    private static final String ALIAS = "friday_alici_github_token_v1";
    private static final String ENCRYPTED_KEY = "tok.enc";
    private static final String LEGACY_KEY = "tok";
    private static final String MEMORY_KEY = "mk_enc";
    private static final String HOME_KEY = "home_enc";
    private static final int IV_BYTES = 12;
    private static final int TAG_BITS = 128;

    private ReceiverTokenStore() { }

    static String getToken(Context context) {
        synchronized (LOCK) {
            SharedPreferences prefs = ReceiverService.prefs(context);
            String encrypted = prefs.getString(ENCRYPTED_KEY, "");
            if (!encrypted.isEmpty()) {
                try {
                    return decrypt(encrypted);
                } catch (Exception e) {
                    // A missing/invalidated Keystore key must fail closed. Do not
                    // fall back to or recreate a plaintext bearer credential.
                    prefs.edit().remove(ENCRYPTED_KEY).remove(LEGACY_KEY).commit();
                    return "";
                }
            }

            String legacy = prefs.getString(LEGACY_KEY, "");
            if (legacy.isEmpty()) return "";
            try {
                writeEncrypted(prefs, legacy);
                return legacy;
            } catch (Exception e) {
                // Migration failed: remove the old plaintext value and require pairing again.
                prefs.edit().remove(LEGACY_KEY).remove(ENCRYPTED_KEY).commit();
                return "";
            }
        }
    }

    /** The shared memory's key, "" when it is not encrypted. Throws when it is there but cannot be read:
     *  going on without it would write readable text. */
    static String getMemoryKey(Context context) throws Exception {
        synchronized (LOCK) {
            String encrypted = ReceiverService.prefs(context).getString(MEMORY_KEY, "");
            return encrypted.isEmpty() ? "" : decrypt(encrypted);
        }
    }

    static void save(Context context, String token, String gistId, String name, String memoryKey) throws Exception {
        synchronized (LOCK) {
            String value = token == null ? "" : token.trim();
            String gist = gistId == null ? "" : gistId.trim();
            if (value.isEmpty() || gist.isEmpty()) throw new IllegalArgumentException("GitHub bağlantısı eksik.");
            String encrypted = encrypt(value);
            SharedPreferences.Editor edit = ReceiverService.prefs(context).edit()
                    .putString(ENCRYPTED_KEY, encrypted)
                    .remove(LEGACY_KEY)
                    .putString("gist", gist);
            if (memoryKey == null || memoryKey.isEmpty()) edit.remove(MEMORY_KEY);
            else edit.putString(MEMORY_KEY, encrypt(memoryKey));
            if (name != null && !name.trim().isEmpty()) edit.putString("name", name.trim());
            if (!edit.commit()) throw new IllegalStateException("Şifreli bağlantı kaydedilemedi.");
        }
    }

    /** The devices of the house with the keys they gave (HomeDevices.java), sealed like the token. */
    static String getHome(Context context) {
        synchronized (LOCK) {
            String encrypted = ReceiverService.prefs(context).getString(HOME_KEY, "");
            try { return encrypted.isEmpty() ? "" : decrypt(encrypted); } catch (Exception e) { return ""; }
        }
    }

    static void saveHome(Context context, String text) throws Exception {
        synchronized (LOCK) {
            if (!ReceiverService.prefs(context).edit().putString(HOME_KEY, encrypt(text)).commit()) throw new IllegalStateException("Cihazlar kaydedilemedi.");
        }
    }

    static void clear(Context context) {
        synchronized (LOCK) {
            ReceiverService.prefs(context).edit()
                    .remove(LEGACY_KEY).remove(ENCRYPTED_KEY).remove(MEMORY_KEY).commit();
        }
    }

    private static void writeEncrypted(SharedPreferences prefs, String token) throws Exception {
        String encrypted = encrypt(token);
        boolean saved = prefs.edit()
                .putString(ENCRYPTED_KEY, encrypted)
                .remove(LEGACY_KEY)
                .commit();
        if (!saved) throw new IllegalStateException("Şifreli token kaydedilemedi.");
    }

    private static SecretKey key() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (!store.containsAlias(ALIAS)) {
            KeyGenerator generator = KeyGenerator.getInstance(
                    KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            generator.init(new KeyGenParameterSpec.Builder(
                    ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setRandomizedEncryptionRequired(true)
                    .build());
            generator.generateKey();
        }
        java.security.Key found = store.getKey(ALIAS, null);
        if (!(found instanceof SecretKey)) throw new IllegalStateException("Android Keystore anahtarı bulunamadı.");
        return (SecretKey) found;
    }

    private static String encrypt(String value) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key());
        byte[] iv = cipher.getIV();
        byte[] ciphertext = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
        ByteBuffer packed = ByteBuffer.allocate(iv.length + ciphertext.length);
        packed.put(iv).put(ciphertext);
        return Base64.encodeToString(packed.array(), Base64.NO_WRAP);
    }

    private static String decrypt(String encoded) throws Exception {
        byte[] packed = Base64.decode(encoded, Base64.NO_WRAP);
        if (packed.length <= IV_BYTES + 16) throw new IllegalArgumentException("Şifreli token verisi bozuk.");
        byte[] iv = new byte[IV_BYTES];
        byte[] ciphertext = new byte[packed.length - IV_BYTES];
        System.arraycopy(packed, 0, iv, 0, IV_BYTES);
        System.arraycopy(packed, IV_BYTES, ciphertext, 0, ciphertext.length);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(TAG_BITS, iv));
        return new String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8);
    }
}
