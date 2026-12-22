package com.aether.alici;

import android.util.Base64;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** Encryption of the shared memory; same format as core/memory_vault.py and web/vault.js:
 *  FRIDAY1.&lt;kid&gt;.&lt;nonce&gt;.&lt;ciphertext+tag&gt;, AES-256-GCM, the file name is authenticated. */
final class Vault {
    static final String PREFIX = "FRIDAY1.";
    private static final int B64 = Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING;

    private Vault() { }

    static boolean valid(String key) { return key != null && key.matches("[0-9a-f]{64}"); }

    static boolean isSealed(String text) { return text != null && text.startsWith(PREFIX); }

    static boolean plainOk(String name) { return "README.md".equals(name) || "moved.json".equals(name); }

    private static byte[] bytes(String hex) {
        byte[] out = new byte[hex.length() / 2];
        for (int i = 0; i < out.length; i++) out[i] = (byte) Integer.parseInt(hex.substring(i * 2, i * 2 + 2), 16);
        return out;
    }

    private static String kid(byte[] key) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        md.update("friday-memory-kid|".getBytes(StandardCharsets.UTF_8));
        byte[] h = md.digest(key);
        StringBuilder s = new StringBuilder();
        for (int i = 0; i < 4; i++) s.append(String.format(java.util.Locale.ROOT, "%02x", h[i] & 0xff));
        return s.toString();
    }

    private static Cipher cipher(int mode, byte[] key, byte[] iv, String kid, String name) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, iv));
        c.updateAAD((PREFIX + kid + "|" + name).getBytes(StandardCharsets.UTF_8));
        return c;
    }

    static String seal(String key, String name, String text) throws Exception {
        if (!valid(key)) throw new Exception("ortak hafıza anahtarı geçersiz");
        byte[] raw = bytes(key), iv = new byte[12];
        new SecureRandom().nextBytes(iv);
        String kid = kid(raw);
        byte[] box = cipher(Cipher.ENCRYPT_MODE, raw, iv, kid, name).doFinal(text.getBytes(StandardCharsets.UTF_8));
        return PREFIX + kid + "." + Base64.encodeToString(iv, B64) + "." + Base64.encodeToString(box, B64);
    }

    static String unseal(String key, String name, String text) throws Exception {
        if (!valid(key)) throw new Exception("ortak hafıza şifreli; kurulum bağlantısını yeniden aç");
        String[] p = text.split("\\.");
        byte[] raw = bytes(key);
        String kid = kid(raw);
        if (p.length != 4 || !kid.equals(p[1])) throw new Exception("ortak hafıza başka anahtarla şifreli; yeniden eşleştir");
        return new String(cipher(Cipher.DECRYPT_MODE, raw, Base64.decode(p[2], B64), kid, name)
                .doFinal(Base64.decode(p[3], B64)), StandardCharsets.UTF_8);
    }
}
