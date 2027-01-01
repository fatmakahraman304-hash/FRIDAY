package com.friday.alici;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Base64;

/** Runs the Alıcı's HomeDevices on this computer: first line the ports {"lg": 1234}, then an order a line; every answer is a base64 line,
 *  what it tells in the middle begins with "+". "?" answers what is stored, "#" the list without keys. */
public final class HomeCli {
    private static String kept = "";

    private static void say(String mark, String text) {
        System.out.println(mark + Base64.getEncoder().encodeToString(text.getBytes(StandardCharsets.UTF_8)));
        System.out.flush();
    }

    public static void main(String[] a) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        org.json.JSONObject ports = new org.json.JSONObject(in.readLine());
        for (String k : HomeDevices.PORTS.keySet().toArray(new String[0])) HomeDevices.PORTS.put(k, ports.optInt(k, 1));
        HomeDevices.anyAddress = !ports.optBoolean("strict");
        HomeDevices.pairSeconds = 3;
        HomeDevices home = new HomeDevices(new HomeDevices.Store() {
            @Override public String load() { return kept; }
            @Override public void save(String text) { kept = text; }
        }, new HomeDevices.Net() {
            @Override public String gateway() { return ports.optString("gateway"); }
            @Override public String own() { return ""; }
        });
        for (String line; (line = in.readLine()) != null; )
            say("", "?".equals(line) ? kept : "#".equals(line) ? home.list(false).toString() : home.run(line, t -> say("+", t)));
    }
}
