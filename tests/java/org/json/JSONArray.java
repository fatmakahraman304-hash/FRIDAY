package org.json;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
/** Test stand-in for Android's class: what HomeDevices.java uses of it. */
public class JSONArray {
    final List<Object> list = new ArrayList<>();
    public JSONArray() { }
    public JSONArray(Collection<?> c) { list.addAll(c); }
    public JSONArray put(Object o) { list.add(o); return this; }
    public int length() { return list.size(); }
    public Object opt(int i) { return i < 0 || i >= list.size() ? null : list.get(i); }
    private Object need(int i) throws JSONException { Object o = opt(i); if (o == null) throw new JSONException("No value at " + i); return o; }
    public String optString(int i) { Object o = opt(i); return o == null ? "" : String.valueOf(o); }
    public int optInt(int i) { Object o = opt(i); return o instanceof Number ? ((Number) o).intValue() : 0; }
    public String getString(int i) throws JSONException { return String.valueOf(need(i)); }
    public JSONObject optJSONObject(int i) { Object o = opt(i); return o instanceof JSONObject ? (JSONObject) o : null; }
    public JSONArray optJSONArray(int i) { Object o = opt(i); return o instanceof JSONArray ? (JSONArray) o : null; }
    public JSONObject getJSONObject(int i) throws JSONException { JSONObject o = optJSONObject(i); if (o == null) throw new JSONException("no object at " + i); return o; }
    public JSONArray getJSONArray(int i) throws JSONException { JSONArray o = optJSONArray(i); if (o == null) throw new JSONException("no array at " + i); return o; }
    @Override public String toString() { StringBuilder b = new StringBuilder(); JSONObject.write(b, this); return b.toString(); }
}
