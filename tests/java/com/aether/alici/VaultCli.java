package com.aether.alici;
/** seal|open key name text — runs the receiver's real Vault on a desktop JVM. */
public final class VaultCli {
    public static void main(String[] a) throws Exception {
        String t = new String(java.util.Base64.getDecoder().decode(a[3]), "UTF-8");
        String r = a[0].equals("seal") ? Vault.seal(a[1], a[2], t) : Vault.unseal(a[1], a[2], t);
        System.out.print(java.util.Base64.getEncoder().encodeToString(r.getBytes("UTF-8")));
    }
}
