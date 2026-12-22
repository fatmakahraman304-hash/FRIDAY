package android.util;
/** Test stand-in for Android's class (only the flags Vault.java uses). */
public final class Base64 {
    public static final int NO_PADDING = 1, NO_WRAP = 2, URL_SAFE = 8;
    public static byte[] decode(String s, int f) { return java.util.Base64.getUrlDecoder().decode(s); }
    public static String encodeToString(byte[] b, int f) { return java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(b); }
}
