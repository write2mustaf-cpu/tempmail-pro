package com.bhnsoftech.tempmailpro

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities

/**
 * Thirty-six megabytes on someone else's data plan deserves a word. The press on "update now" is the consent, so the
 * transfer runs either way; the status line just says which network it is running on.
 */
internal object UpdateNetwork {
    fun isMetered(context: Context): Boolean {
        val manager = context.getSystemService(ConnectivityManager::class.java) ?: return true
        val network = manager.activeNetwork ?: return true
        val capabilities = manager.getNetworkCapabilities(network) ?: return true
        return !capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)
    }
}
