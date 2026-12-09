package org.smartnutri.smartnutri_app

import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CHANNEL)
            .setMethodCallHandler { call, result ->
                try {
                    when (call.method) {
                        "read" -> result.success(readCredential())
                        "write" -> {
                            val origin = call.argument<String>("origin")
                            val token = call.argument<String>("token")
                            if (origin.isNullOrBlank() || token.isNullOrBlank()) {
                                result.error("invalid_credential", "Credential is invalid.", null)
                            } else {
                                writeCredential(origin, token)
                                result.success(null)
                            }
                        }
                        "clear" -> {
                            getSharedPreferences(PREFERENCES, MODE_PRIVATE)
                                .edit()
                                .remove(CREDENTIAL)
                                .commit()
                            result.success(null)
                        }
                        else -> result.notImplemented()
                    }
                } catch (_: Exception) {
                    result.error("secure_storage_unavailable", "Secure token storage is unavailable.", null)
                }
            }
    }

    private fun readCredential(): Map<String, String>? {
        val encoded = getSharedPreferences(PREFERENCES, MODE_PRIVATE).getString(CREDENTIAL, null)
            ?: return null
        val packed = Base64.decode(encoded, Base64.NO_WRAP)
        if (packed.size <= IV_BYTES) throw IllegalStateException("Stored credential is invalid")
        val iv = packed.copyOfRange(0, IV_BYTES)
        val ciphertext = packed.copyOfRange(IV_BYTES, packed.size)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(TAG_BITS, iv))
        val decoded = JSONObject(String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8))
        return mapOf("origin" to decoded.getString("origin"), "token" to decoded.getString("token"))
    }

    private fun writeCredential(origin: String, token: String) {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val payload = JSONObject().put("origin", origin).put("token", token)
            .toString().toByteArray(StandardCharsets.UTF_8)
        val encrypted = cipher.doFinal(payload)
        val packed = ByteBuffer.allocate(cipher.iv.size + encrypted.size)
            .put(cipher.iv)
            .put(encrypted)
            .array()
        val committed = getSharedPreferences(PREFERENCES, MODE_PRIVATE)
            .edit()
            .putString(CREDENTIAL, Base64.encodeToString(packed, Base64.NO_WRAP))
            .commit()
        if (!committed) throw IllegalStateException("Credential could not be stored")
    }

    private fun getOrCreateKey(): SecretKey {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) {
            throw IllegalStateException("Android Keystore AES-GCM requires API 23")
        }
        val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }
        (keyStore.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .setRandomizedEncryptionRequired(true)
                .build(),
        )
        return generator.generateKey()
    }

    companion object {
        private const val CHANNEL = "org.smartnutri/secure_token_vault"
        private const val PREFERENCES = "smartnutri_encrypted_credentials"
        private const val CREDENTIAL = "origin_token_v1"
        private const val KEY_ALIAS = "smartnutri_api_token_v1"
        private const val ANDROID_KEYSTORE = "AndroidKeyStore"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val IV_BYTES = 12
        private const val TAG_BITS = 128
    }
}
