package org.json;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;
/** Test stand-in for Android's class: what HomeDevices.java uses of it. */
public class JSONObject {
    public static final Object NULL = new Object() { @Override public String toString() { return "null"; } };
    final Map<String, Object> map = new LinkedHashMap<>();
    public JSONObject() { }
    public JSONObject(String s) throws JSONException {
        Reader r = new Reader(s);
        Object o = r.value();
        if (!(o instanceof JSONObject)) throw new JSONException("no object");
        map.putAll(((JSONObject) o).map);
    }
    public JSONObject put(String k, Object v) throws JSONException { if (v == null) map.remove(k); else map.put(k, v); return this; }
    public Object remove(String k) { return map.remove(k); }
    public boolean has(String k) { return map.containsKey(k); }
    public Iterator<String> keys() { return new java.util.ArrayList<>(map.keySet()).iterator(); }
    public Object opt(String k) { return map.get(k); }
    public Object get(String k) throws JSONException { Object o = map.get(k); if (o == null) throw new JSONException("No value for " + k); return o; }
    public String optString(String k) { return optString(k, ""); }
    public String optString(String k, String d) { Object o = map.get(k); return o == null ? d : String.valueOf(o); }
    public boolean optBoolean(String k) { return optBoolean(k, false); }
    public boolean optBoolean(String k, boolean d) { Object o = map.get(k); return o instanceof Boolean ? (Boolean) o : o != null && "true".equalsIgnoreCase(String.valueOf(o)) || (o == null || !"false".equalsIgnoreCase(String.valueOf(o))) && d; }
    public int optInt(String k, int d) { Object o = map.get(k); return o instanceof Number ? ((Number) o).intValue() : d; }
    public int getInt(String k) throws JSONException { Object o = get(k); if (!(o instanceof Number)) try { return Integer.parseInt(String.valueOf(o)); } catch (NumberFormatException e) { throw new JSONException(k); } return ((Number) o).intValue(); }
    public String getString(String k) throws JSONException { return String.valueOf(get(k)); }
    public JSONObject optJSONObject(String k) { Object o = map.get(k); return o instanceof JSONObject ? (JSONObject) o : null; }
    public JSONArray optJSONArray(String k) { Object o = map.get(k); return o instanceof JSONArray ? (JSONArray) o : null; }
    public JSONObject getJSONObject(String k) throws JSONException { JSONObject o = optJSONObject(k); if (o == null) throw new JSONException("no object " + k); return o; }
    public JSONArray getJSONArray(String k) throws JSONException { JSONArray o = optJSONArray(k); if (o == null) throw new JSONException("no array " + k); return o; }
    @Override public String toString() { StringBuilder b = new StringBuilder(); write(b, this); return b.toString(); }

    static void write(StringBuilder b, Object o) {
        if (o instanceof JSONObject) {
            b.append('{'); String c = "";
            for (Map.Entry<String, Object> e : ((JSONObject) o).map.entrySet()) { b.append(c); write(b, e.getKey()); b.append(':'); write(b, e.getValue()); c = ","; }
            b.append('}');
        } else if (o instanceof JSONArray) {
            b.append('['); String c = "";
            for (Object x : ((JSONArray) o).list) { b.append(c); write(b, x); c = ","; }
            b.append(']');
        } else if (o instanceof Number || o instanceof Boolean || o == NULL) b.append(o);
        else {
            b.append('"');
            for (char c : String.valueOf(o).toCharArray()) { if (c == '"' || c == '\\') b.append('\\').append(c); else if (c < 32) b.append(String.format("\\u%04x", (int) c)); else b.append(c); }
            b.append('"');
        }
    }

    private static final class Reader {
        private final String s; private int i;
        Reader(String s) { this.s = s; }
        private char peek() throws JSONException { while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++; if (i >= s.length()) throw new JSONException("end"); return s.charAt(i); }
        Object value() throws JSONException {
            char c = peek();
            if (c == '{') {
                JSONObject o = new JSONObject(); i++;
                while (peek() != '}') { String k = String.valueOf(value()); if (peek() != ':') throw new JSONException("colon"); i++; o.map.put(k, value()); if (peek() == ',') i++; }
                i++; return o;
            }
            if (c == '[') { JSONArray a = new JSONArray(); i++; while (peek() != ']') { a.list.add(value()); if (peek() == ',') i++; } i++; return a; }
            if (c == '"') {
                StringBuilder b = new StringBuilder(); i++;
                while (i < s.length() && s.charAt(i) != '"') {
                    char x = s.charAt(i++);
                    if (x == '\\') { x = s.charAt(i++); if (x == 'u') { x = (char) Integer.parseInt(s.substring(i, i + 4), 16); i += 4; } else if (x == 'n') x = '\n'; else if (x == 't') x = '\t'; else if (x == 'r') x = '\r'; }
                    b.append(x);
                }
                i++; return b.toString();
            }
            int from = i;
            while (i < s.length() && ",]} \n\r\t".indexOf(s.charAt(i)) < 0) i++;
            String w = s.substring(from, i);
            if (w.equals("true") || w.equals("false")) return Boolean.valueOf(w);
            if (w.equals("null")) return NULL;
            try { return w.matches("-?\\d{1,9}") ? (Object) Integer.valueOf(w) : Double.valueOf(w); } catch (NumberFormatException e) { throw new JSONException(w); }
        }
    }
}
