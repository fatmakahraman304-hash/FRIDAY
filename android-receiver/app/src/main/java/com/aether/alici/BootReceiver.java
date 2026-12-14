package com.aether.alici;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** The device was switched on (or the app updated): start listening again. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        ReceiverService.start(ctx);
        // On a phone, FRIDAY in the background: calls and messages at once. Android gives the
        // microphone (the wake word) once FRIDAY has been opened after the restart.
        if (DeviceOps.isPhone(ctx)) PhoneService.start(ctx);
        Ring.rearm(ctx);                 // "FRIDAY arıyor" set for later survives a restart
    }
}
