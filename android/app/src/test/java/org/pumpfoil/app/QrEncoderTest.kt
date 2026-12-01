package org.pumpfoil.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.math.BigInteger

/**
 * Eigener QR-Encoder (QrEncoder.kt, nach Nayuki): Bau-Eigenschaften (Groesse, Finder, Format-/Versionsbits) und Vergleich
 * mit Referenzmatrizen. Die Referenzen sind mit Nayukis Python-Fassung erzeugt (python/qrcodegen.py, gleiche Regeln,
 * eigenstaendig geschrieben): QrCode.encode_binary(url.encode(), Ecc.MEDIUM); je Zeile die Module als Hex-Zahl,
 * links = hoechstes Bit.
 */
class QrEncoderTest {
    private class Referenz(val url: String, val version: Int, val mask: Int, val zeilen: String)

    private val referenzen = listOf(
        Referenz("https://pumpfoil.org/teams/beispiel", 3, 2,
            "1fc9377f,10450041,1758515d,1752095d,1753e75d,1057e541,1fd5557f,12b300,17cf4a7c,16ae1ef1,84e3110" +
            "," + "78c73da,13fd282c,163ed3f1,441fc7c,aea262,19e94d0c,1f981ff5,117d29f4,16296332,12543bf7,11d51f,1fc6ff5c" +
            "," + "10548711,175779f6,175e152f,175073fe,1041a15a,1fdc489c"),
        Referenz("https://pumpfoil.org/teams/beispiel-team/join-a1B2c3D4e5F6", 4, 2,
            "1fce9327f,104df1541,1752b7a5d,175d7e15d,1750a125d,105e31441,1fd55557f,1f66d00,17c3e877c,1e235626d" +
            "," + "ee821d16,52947d9e,8ca295b9,bb07624f,145a018ce,83bd2ecc,1f47886b1,1da017aed,1057308f6,8a212cbc" +
            "," + "d508c338,1711e3649,1353e4d26,169d92b05,12c4a93f1,1687917,1fc5b1b56,105003f1f,175ef3df8,1759ce39b" +
            "," + "1759a07ec,104b528dc,1fdcb87ea"),
        Referenz("https://pumpfoil.org/teams/" + "x".repeat(150) + "/apply-0123456789", 10, 0,
            "1fc440bddd4d67f,1056e6e77747a41,1748484232e065d,1744e918a84825d,17534cb7fd5ea5d,104727a467f5441" +
            "," + "1fd55555555557f,43b3455dda00,154a326ff375612,17bd6b0e242202d,187ae8948689987,8853bf0d8d9fd2" +
            "," + "17fa1299797f678,ebdeb94282a02f,1a76f8818188987,d05eb55ddfdf93,1776d227777f6b9,93d0b4e22320ad" +
            "," + "1cf2e2d48890987,895e4b15d1dfd2,16ebd56b3797678,8aa084e628202d,1cc5e5d448b8a97,18b4e1b1ed5f9d2" +
            "," + "1ec3d76b67b7678,ab0a4e322302d,5f5e7d7e88b3f7,1916afbc5bdd312,55187657f75d58,f1aca44682031d" +
            "," + "17f6d75fcd8a3f7,1f272f3756d9d72,f6157f63a73528,170a1a28a32a28e,175627b9ca88ad6,19377f2f5dd5d72" +
            "," + "b6944a53777529,130a590da21a28d,10d60d94c8a0a57,1b3742355ddddf2,bee47663757528,13035c88a2a22c1" +
            "," + "10d20d99c8b8b57,ab94f374d1f4f2,1b6342665777428,1bb85788022218d,14f042995809bd7,1f090c3717df542" +
            "," + "703667f375df8,19d38c642011d,1fc162554788b57,10494c7c5ed9d12,1750d69ff57b7f8,17493355e02a1de" +
            "," + "175992034888b75,10418c9a1df5e22,1fd0b7acb77348b"),
    )

    @Test fun gleichWieReferenz() {
        for (r in referenzen) {
            val q = QrEncoder.encode(r.url, QrEcc.MEDIUM)
            assertEquals(r.url, r.version, q.version)
            assertEquals(r.url, r.mask, q.mask)
            val zeilen = r.zeilen.split(",")
            assertEquals(q.size, zeilen.size)
            zeilen.forEachIndexed { y, hex ->
                val bits = BigInteger(hex, 16)
                for (x in 0 until q.size) assertEquals("${r.url.take(40)} ($x,$y)", bits.testBit(q.size - 1 - x), q.dunkel(x, y))
            }
        }
    }

    @Test fun groesseUndFinder() {
        for (u in listOf("https://pumpfoil.org/teams/a", "https://pumpfoil.org/teams/beispiel/join-" + "z".repeat(300))) {
            val q = QrEncoder.encode(u)
            assertEquals(4 * q.version + 17, q.size)
            // Finder 7x7 in drei Ecken: Rand dunkel, Ring hell, Kern 3x3 dunkel; daneben die helle Trennlinie
            for ((ox, oy) in listOf(0 to 0, q.size - 7 to 0, 0 to q.size - 7)) {
                for (dy in 0 until 7) for (dx in 0 until 7) {
                    val d = maxOf(kotlin.math.abs(dx - 3), kotlin.math.abs(dy - 3))
                    assertEquals("Finder $ox,$oy", d != 2, q.dunkel(ox + dx, oy + dy))
                }
            }
            assertTrue(!q.dunkel(7, 0) && !q.dunkel(q.size - 8, 0) && !q.dunkel(7, q.size - 1))
            assertTrue("dunkles Modul", q.dunkel(8, q.size - 8))
        }
    }

    @Test fun formatBitsGueltig() {
        for (u in listOf("https://pumpfoil.org/teams/a", "https://pumpfoil.org/teams/b/apply-1234567890ab")) {
            val q = QrEncoder.encode(u)
            fun m(x: Int, y: Int) = if (q.dunkel(x, y)) 1 else 0
            // Kopie 1 um den Finder oben links, Kopie 2 oben rechts/unten links (Bit i wie in der Norm)
            var a = 0
            var b = 0
            val pos1 = (0..5).map { 8 to it } + listOf(8 to 7, 8 to 8, 7 to 8) + (9 until 15).map { (14 - it) to 8 }
            pos1.forEachIndexed { i, (x, y) -> a = a or (m(x, y) shl i) }
            for (i in 0 until 8) b = b or (m(q.size - 1 - i, 8) shl i)
            for (i in 8 until 15) b = b or (m(8, q.size - 15 + i) shl i)
            assertEquals("beide Kopien gleich", a, b)
            val roh = a xor 0x5412
            val daten = roh ushr 10
            var rem = daten
            repeat(10) { rem = (rem shl 1) xor ((rem ushr 9) * 0x537) }
            assertEquals("BCH-Rest", roh and 0x3FF, rem and 0x3FF)
            assertEquals(q.ecc.formatBits, daten ushr 3)
            assertEquals(q.mask, daten and 7)
            assertTrue(q.ecc.ordinal >= QrEcc.MEDIUM.ordinal)
        }
    }

    @Test fun versionsInfoAbVersion7() {
        val q = QrEncoder.encode("https://pumpfoil.org/teams/" + "y".repeat(200))
        assertTrue(q.version >= 7)
        var v = 0
        for (i in 0 until 18) if (q.dunkel(q.size - 11 + i % 3, i / 3)) v = v or (1 shl i)
        assertEquals(q.version, v ushr 12)
        var rem = v ushr 12
        repeat(12) { rem = (rem shl 1) xor ((rem ushr 11) * 0x1F25) }
        assertEquals(v and 0xFFF, rem and 0xFFF)
    }
}
