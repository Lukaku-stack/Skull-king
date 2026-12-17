package com.example.skullking.server

import android.content.Context
import fi.iki.elonen.NanoHTTPD
import org.json.JSONObject
import java.io.InputStream

class AndroidLocalServer(
    private val context: Context,
    val port: Int = 3000,
    private val getLocalIp: () -> String
) : NanoHTTPD(port) {

    override fun serve(session: IHTTPSession): Response {
        val rawUri = session.uri
        val cleanUri = if (rawUri == "/") "/host.html" else rawUri.substringBefore("?")

        if (cleanUri == "/api/info") {
            val ip = getLocalIp()
            val clientUrl = "http://$ip:$port/client.html"
            val json = JSONObject().apply {
                put("local_ip", ip)
                put("client_url", clientUrl)
                put("qr_code", "https://api.qrserver.com/v1/create-qr-code/?size=250x250&data=${clientUrl}")
            }
            val res = newFixedLengthResponse(
                Response.Status.OK,
                "application/json",
                json.toString()
            )
            res.addHeader("Access-Control-Allow-Origin", "*")
            return res
        }

        val assetPath = "public" + if (cleanUri.startsWith("/")) cleanUri else "/$cleanUri"

        return try {
            val bytes = context.assets.open(assetPath).use { it.readBytes() }
            val mimeType = getMimeType(assetPath)

            val response = newFixedLengthResponse(
                Response.Status.OK,
                mimeType,
                java.io.ByteArrayInputStream(bytes),
                bytes.size.toLong()
            )
            response.addHeader("Access-Control-Allow-Origin", "*")
            response.addHeader("Cache-Control", "no-cache, no-store, must-revalidate")
            response.addHeader("Pragma", "no-cache")
            response.addHeader("Expires", "0")
            response
        } catch (e: Exception) {
            newFixedLengthResponse(Response.Status.NOT_FOUND, "text/plain", "404 Not Found: $assetPath")
        }
    }

    private fun getMimeType(path: String): String {
        return when {
            path.endsWith(".html") -> "text/html; charset=utf-8"
            path.endsWith(".css") -> "text/css; charset=utf-8"
            path.endsWith(".js") -> "application/javascript; charset=utf-8"
            path.endsWith(".jpg") || path.endsWith(".jpeg") -> "image/jpeg"
            path.endsWith(".png") -> "image/png"
            path.endsWith(".json") -> "application/json"
            else -> "text/plain"
        }
    }
}
