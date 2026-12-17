package com.example.skullking

import android.annotation.SuppressLint
import android.graphics.Color
import android.os.Bundle
import android.view.Gravity
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import com.example.skullking.server.AndroidGameEngine
import com.example.skullking.server.AndroidLocalServer
import com.example.skullking.server.AndroidWebSocketServer
import com.example.skullking.server.NetworkUtils

class MainActivity : ComponentActivity() {

    private lateinit var webView: WebView
    private lateinit var ipStatusTextView: TextView

    private var localHttpServer: AndroidLocalServer? = null
    private var webSocketServer: AndroidWebSocketServer? = null
    private val gameEngine = AndroidGameEngine()

    private var currentLocalIp: String = "127.0.0.1"

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        currentLocalIp = NetworkUtils.getLocalIpAddress(this)

        startEmbeddedServers()

        val rootLayout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.MATCH_PARENT
            )
        }

        val topBar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(16, 12, 16, 12)
            setBackgroundColor(0xFF0F172A.toInt())
            gravity = Gravity.CENTER_VERTICAL
        }

        ipStatusTextView = TextView(this).apply {
            text = "📍 Host IP: http://$currentLocalIp:3000"
            setTextColor(Color.parseColor("#F5C250"))
            textSize = 14f
            typeface = android.graphics.Typeface.DEFAULT_BOLD
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.0f)
        }

        val btnConnectHost = Button(this).apply {
            text = "📺 Mesa Host"
            setBackgroundColor(Color.parseColor("#1E293B"))
            setTextColor(Color.WHITE)
            setOnClickListener {
                webView.loadUrl("http://localhost:3000/host.html")
            }
        }

        val btnConnectClient = Button(this).apply {
            text = "📱 Jugador"
            setBackgroundColor(Color.parseColor("#1E293B"))
            setTextColor(Color.WHITE)
            setOnClickListener {
                webView.loadUrl("http://localhost:3000/client.html")
            }
        }

        topBar.addView(ipStatusTextView)
        topBar.addView(btnConnectHost)
        topBar.addView(btnConnectClient)

        webView = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.MATCH_PARENT
            )
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
                    url?.let { view?.loadUrl(it) }
                    return true
                }
            }
            webChromeClient = WebChromeClient()

            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.databaseEnabled = true
            settings.allowFileAccess = true
            settings.mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
        }

        rootLayout.addView(topBar)
        rootLayout.addView(webView)

        setContentView(rootLayout)

        webView.loadUrl("http://localhost:3000/host.html")
    }

    private fun startEmbeddedServers() {
        try {
            localHttpServer = AndroidLocalServer(this, port = 3000) { currentLocalIp }
            localHttpServer?.start()

            webSocketServer = AndroidWebSocketServer(port = 3001, gameEngine = gameEngine) { currentLocalIp }
            webSocketServer?.start()
        } catch (e: Exception) {
            e.printStackTrace()
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        try {
            localHttpServer?.stop()
            webSocketServer?.stop()
        } catch (e: Exception) {
            e.printStackTrace()
        }
    }

    override fun onBackPressed() {
        if (::webView.isInitialized && webView.canGoBack()) {
            webView.goBack()
        } else {
            super.onBackPressed()
        }
    }
}
