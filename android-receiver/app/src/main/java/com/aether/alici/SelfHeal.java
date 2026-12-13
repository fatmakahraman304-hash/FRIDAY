package com.aether.alici;

import android.content.Context;
import android.content.pm.PackageManager;
import android.provider.Settings;

/**
 * Some projector ROMs switch third-party accessibility services off as soon as the user
 * leaves Settings. When the owner has granted WRITE_SECURE_SETTINGS once over ADB, the
 * Alıcı puts its own service back; without that grant it does nothing.
 */
final class SelfHeal {
    /** This build's service (the debug build's package ends in .debug). */
    static String service(Context ctx) { return ctx.getPackageName() + "/" + RemoteAccessibility.class.getName(); }

    static boolean canHeal(Context ctx) {
        return ctx.checkSelfPermission("android.permission.WRITE_SECURE_SETTINGS") == PackageManager.PERMISSION_GRANTED;
    }

    /** @return true when the service is (now) listed as enabled. */
    static boolean ensure(Context ctx) {
        try {
            String cur = Settings.Secure.getString(ctx.getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            if (cur == null) cur = "";
            String me = service(ctx);
            if (cur.contains(me)) return true;
            if (!canHeal(ctx)) return false;
            String next = cur.isEmpty() ? me : cur + ":" + me;
            Settings.Secure.putString(ctx.getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES, next);
            Settings.Secure.putString(ctx.getContentResolver(), Settings.Secure.ACCESSIBILITY_ENABLED, "1");
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private SelfHeal() { }
}
