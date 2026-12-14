package com.aether.alici;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** A scheduled "FRIDAY arıyor" is due. */
public class RingReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        String id = i == null ? null : i.getStringExtra("id");
        if (id != null) Ring.fire(c, id);
    }
}
