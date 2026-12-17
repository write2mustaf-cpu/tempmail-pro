package com.bhnsoftech.tempmailpro

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest

/**
 * Thirty-six megabytes on someone else's data plan is not a decision the app takes for them. An unmetered network
 * starts the transfer at once; a metered one waits, and the transfer starts by itself when Wi-Fi appears.
 */
internal object UpdateNetwork {
    fun mayStartNow(
        mandatory: Boolean,
        metered: Boolean,
    ): Boolean = mandatory || !metered

    fun isMetered(context: Context): Boolean {
        val manager = context.getSystemService(ConnectivityManager::class.java) ?: return true
        val network = manager.activeNetwork ?: return true
        val capabilities = manager.getNetworkCapabilities(network) ?: return true
        return !capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)
    }

    /** Calls [action] when an unmetered network is available; the returned lambda unregisters the callback. */
    fun whenUnmetered(
        context: Context,
        action: () -> Unit,
    ): () -> Unit {
        val manager = context.getSystemService(ConnectivityManager::class.java) ?: return {}
        val request =
            NetworkRequest
                .Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)
                .build()
        val callback =
            object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) = action()
            }
        val registered = runCatching { manager.registerNetworkCallback(request, callback) }.isSuccess
        return {
            if (registered) runCatching { manager.unregisterNetworkCallback(callback) }
            Unit
        }
    }
}
