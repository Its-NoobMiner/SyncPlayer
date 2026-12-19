package ir.sculkmc.syncplayer

import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.Charset

internal object SubtitleText {
    private const val LIMIT = 8 * 1024 * 1024

    fun read(input: InputStream): ByteArray {
        val bytes = ByteArrayOutputStream()
        val block = ByteArray(32768)
        while (true) {
            val count = input.read(block)
            if (count < 0) break
            require(bytes.size() + count <= LIMIT)
            bytes.write(block, 0, count)
        }
        require(bytes.size() > 0)
        return bytes.toByteArray()
    }

    fun decode(bytes: ByteArray): String {
        fun strict(charset: Charset) = charset.newDecoder().decode(ByteBuffer.wrap(bytes)).toString().removePrefix("\uFEFF")
        val prefix = bytes.take(128)
        fun looksWide(index: Int) = prefix.size >= 16 &&
            prefix.indices.count { it % 2 == index && prefix[it].toInt() == 0 } > prefix.size / 4
        return when {
            bytes[0] == 0xff.toByte() && bytes.getOrNull(1) == 0xfe.toByte() -> strict(Charsets.UTF_16LE)
            bytes[0] == 0xfe.toByte() && bytes.getOrNull(1) == 0xff.toByte() -> strict(Charsets.UTF_16BE)
            looksWide(1) -> strict(Charsets.UTF_16LE)
            looksWide(0) -> strict(Charsets.UTF_16BE)
            else -> try {
                strict(Charsets.UTF_8)
            } catch (_: CharacterCodingException) {
                strict(Charset.forName("windows-1256"))
            }
        }
    }
}
