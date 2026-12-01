/*
 * QR-Code-Erzeugung (nur Byte-Modus), nach Kotlin uebertragen und gekuerzt aus:
 *   QR Code generator library (Java), io.nayuki.qrcodegen.QrCode / QrSegment / BitBuffer
 *   https://github.com/nayuki/QR-Code-generator  ·  https://www.nayuki.io/page/qr-code-generator-library
 *
 * Copyright (c) Project Nayuki. (MIT License)
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy of
 * this software and associated documentation files (the "Software"), to deal in
 * the Software without restriction, including without limitation the rights to
 * use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
 * the Software, and to permit persons to whom the Software is furnished to do so,
 * subject to the following conditions:
 * - The above copyright notice and this permission notice shall be included in
 *   all copies or substantial portions of the Software.
 * - The Software is provided "as is", without warranty of any kind, express or
 *   implied, including but not limited to the warranties of merchantability,
 *   fitness for a particular purpose and noninfringement. In no event shall the
 *   authors or copyright holders be liable for any claim, damages or other
 *   liability, whether in an action of contract, tort or otherwise, arising from,
 *   out of or in connection with the Software or the use or other dealings in the
 *   Software.
 *
 * Anpassungen (01.12.2026, statt ZXing als Gradle-Abhaengigkeit, Jan): nur Byte-Modus (UTF-8, fuer Team-Adressen und
 * Einladungslinks), Version 1–40 und Maske automatisch, Fehlerkorrektur mindestens M und — wie im Original — erhoeht,
 * solange die Version gleich bleibt. Ergebnis ist die Modulmatrix ohne Ruhezone.
 */
package org.pumpfoil.app

/** Fertiger QR-Code: `size` = 4·Version+17 Module je Seite, `dunkel(x, y)` = Modul gesetzt. */
class QrMatrix internal constructor(val version: Int, val size: Int, val ecc: QrEcc, val mask: Int, private val module: BooleanArray) {
    fun dunkel(x: Int, y: Int): Boolean = x in 0 until size && y in 0 until size && module[y * size + x]
}

/** Fehlerkorrektur-Stufen, aufsteigend; `formatBits` laut Norm. */
enum class QrEcc(val formatBits: Int) { LOW(1), MEDIUM(0), QUARTILE(3), HIGH(2) }

object QrEncoder {
    private const val MIN_VERSION = 1
    private const val MAX_VERSION = 40

    /** Text als UTF-8-Bytes kodieren. Wirft IllegalArgumentException, wenn er selbst in Version 40 nicht passt. */
    fun encode(text: String, minEcc: QrEcc = QrEcc.MEDIUM, mask: Int = -1): QrMatrix {
        require(mask in -1..7)
        val data = text.toByteArray(Charsets.UTF_8)
        // Kleinste Version, in die die Daten passen (Byte-Modus: 4 Bit Modus + Laengenfeld + 8 Bit je Byte)
        var version = MIN_VERSION
        var usedBits: Int
        while (true) {
            val ccBits = if (version <= 9) 8 else 16
            usedBits = if (data.size >= (1 shl ccBits)) -1 else 4 + ccBits + data.size * 8
            if (usedBits != -1 && usedBits <= numDataCodewords(version, minEcc) * 8) break
            require(version < MAX_VERSION) { "Data too long" }
            version++
        }
        var ecc = minEcc
        for (e in QrEcc.entries) if (usedBits <= numDataCodewords(version, e) * 8) ecc = e

        val bb = BitPuffer()
        bb.anhaengen(0x4, 4)
        bb.anhaengen(data.size, if (version <= 9) 8 else 16)
        for (b in data) bb.anhaengen(b.toInt() and 0xFF, 8)
        val capacity = numDataCodewords(version, ecc) * 8
        bb.anhaengen(0, minOf(4, capacity - bb.laenge))
        bb.anhaengen(0, (8 - bb.laenge % 8) % 8)
        var pad = 0xEC
        while (bb.laenge < capacity) { bb.anhaengen(pad, 8); pad = pad xor 0xEC xor 0x11 }
        val codewords = ByteArray(bb.laenge / 8)
        for (i in 0 until bb.laenge) codewords[i ushr 3] = (codewords[i ushr 3].toInt() or (bb.bit(i) shl (7 - (i and 7)))).toByte()
        return Bau(version, ecc, codewords, mask).ergebnis()
    }

    private class BitPuffer {
        private val bits = ArrayList<Boolean>()
        val laenge get() = bits.size
        fun anhaengen(wert: Int, n: Int) { for (i in n - 1 downTo 0) bits.add(((wert ushr i) and 1) != 0) }
        fun bit(i: Int) = if (bits[i]) 1 else 0
    }

    private class Bau(val version: Int, val ecc: QrEcc, data: ByteArray, maskIn: Int) {
        val size = version * 4 + 17
        val modules = Array(size) { BooleanArray(size) }
        var isFunction = Array(size) { BooleanArray(size) }
        val mask: Int

        init {
            drawFunctionPatterns()
            drawCodewords(addEccAndInterleave(data))
            var msk = maskIn
            if (msk == -1) {
                var minPenalty = Int.MAX_VALUE
                for (i in 0 until 8) {
                    applyMask(i); drawFormatBits(i)
                    val p = penaltyScore()
                    if (p < minPenalty) { msk = i; minPenalty = p }
                    applyMask(i)   // XOR macht es rueckgaengig
                }
            }
            mask = msk
            applyMask(msk)
            drawFormatBits(msk)
        }

        fun ergebnis(): QrMatrix {
            val flach = BooleanArray(size * size)
            for (y in 0 until size) for (x in 0 until size) flach[y * size + x] = modules[y][x]
            return QrMatrix(version, size, ecc, mask, flach)
        }

        private fun setFunction(x: Int, y: Int, dark: Boolean) { modules[y][x] = dark; isFunction[y][x] = true }

        private fun drawFunctionPatterns() {
            for (i in 0 until size) { setFunction(6, i, i % 2 == 0); setFunction(i, 6, i % 2 == 0) }
            drawFinder(3, 3); drawFinder(size - 4, 3); drawFinder(3, size - 4)
            val pos = alignmentPositions()
            val n = pos.size
            for (i in 0 until n) for (j in 0 until n) {
                if (!(i == 0 && j == 0 || i == 0 && j == n - 1 || i == n - 1 && j == 0)) drawAlignment(pos[i], pos[j])
            }
            drawFormatBits(0)
            drawVersion()
        }

        private fun drawFormatBits(msk: Int) {
            val data = ecc.formatBits shl 3 or msk
            var rem = data
            repeat(10) { rem = (rem shl 1) xor ((rem ushr 9) * 0x537) }
            val bits = (data shl 10 or rem) xor 0x5412
            for (i in 0..5) setFunction(8, i, bit(bits, i))
            setFunction(8, 7, bit(bits, 6)); setFunction(8, 8, bit(bits, 7)); setFunction(7, 8, bit(bits, 8))
            for (i in 9 until 15) setFunction(14 - i, 8, bit(bits, i))
            for (i in 0 until 8) setFunction(size - 1 - i, 8, bit(bits, i))
            for (i in 8 until 15) setFunction(8, size - 15 + i, bit(bits, i))
            setFunction(8, size - 8, true)   // immer dunkel
        }

        private fun drawVersion() {
            if (version < 7) return
            var rem = version
            repeat(12) { rem = (rem shl 1) xor ((rem ushr 11) * 0x1F25) }
            val bits = version shl 12 or rem
            for (i in 0 until 18) {
                val b = bit(bits, i); val a = size - 11 + i % 3; val c = i / 3
                setFunction(a, c, b); setFunction(c, a, b)
            }
        }

        private fun drawFinder(x: Int, y: Int) {
            for (dy in -4..4) for (dx in -4..4) {
                val dist = maxOf(kotlin.math.abs(dx), kotlin.math.abs(dy))
                val xx = x + dx; val yy = y + dy
                if (xx in 0 until size && yy in 0 until size) setFunction(xx, yy, dist != 2 && dist != 4)
            }
        }

        private fun drawAlignment(x: Int, y: Int) {
            for (dy in -2..2) for (dx in -2..2) setFunction(x + dx, y + dy, maxOf(kotlin.math.abs(dx), kotlin.math.abs(dy)) != 1)
        }

        private fun addEccAndInterleave(data: ByteArray): ByteArray {
            require(data.size == numDataCodewords(version, ecc))
            val numBlocks = NUM_ERROR_CORRECTION_BLOCKS[ecc.ordinal][version]
            val blockEccLen = ECC_CODEWORDS_PER_BLOCK[ecc.ordinal][version]
            val rawCodewords = numRawDataModules(version) / 8
            val numShortBlocks = numBlocks - rawCodewords % numBlocks
            val shortBlockLen = rawCodewords / numBlocks
            val rsDiv = rsDivisor(blockEccLen)
            val blocks = ArrayList<ByteArray>(numBlocks)
            var k = 0
            for (i in 0 until numBlocks) {
                val dat = data.copyOfRange(k, k + shortBlockLen - blockEccLen + (if (i < numShortBlocks) 0 else 1))
                k += dat.size
                val block = dat.copyOf(shortBlockLen + 1)
                val e = rsRemainder(dat, rsDiv)
                System.arraycopy(e, 0, block, block.size - blockEccLen, e.size)
                blocks.add(block)
            }
            val result = ByteArray(rawCodewords)
            k = 0
            for (i in blocks[0].indices) for (j in blocks.indices) {
                if (i != shortBlockLen - blockEccLen || j >= numShortBlocks) { result[k] = blocks[j][i]; k++ }
            }
            return result
        }

        private fun drawCodewords(data: ByteArray) {
            var i = 0
            var right = size - 1
            while (right >= 1) {
                if (right == 6) right = 5
                for (vert in 0 until size) for (j in 0..1) {
                    val x = right - j
                    val upward = ((right + 1) and 2) == 0
                    val y = if (upward) size - 1 - vert else vert
                    if (!isFunction[y][x] && i < data.size * 8) {
                        modules[y][x] = bit(data[i ushr 3].toInt(), 7 - (i and 7))
                        i++
                    }
                }
                right -= 2
            }
        }

        private fun applyMask(msk: Int) {
            for (y in 0 until size) for (x in 0 until size) {
                val invert = when (msk) {
                    0 -> (x + y) % 2 == 0
                    1 -> y % 2 == 0
                    2 -> x % 3 == 0
                    3 -> (x + y) % 3 == 0
                    4 -> (x / 3 + y / 2) % 2 == 0
                    5 -> x * y % 2 + x * y % 3 == 0
                    6 -> (x * y % 2 + x * y % 3) % 2 == 0
                    else -> ((x + y) % 2 + x * y % 3) % 2 == 0
                }
                if (invert && !isFunction[y][x]) modules[y][x] = !modules[y][x]
            }
        }

        private fun penaltyScore(): Int {
            var result = 0
            for (zeile in 0..1) {   // 0 = Zeilen, 1 = Spalten
                for (a in 0 until size) {
                    var runColor = false
                    var run = 0
                    val history = IntArray(7)
                    for (b in 0 until size) {
                        val c = if (zeile == 0) modules[a][b] else modules[b][a]
                        if (c == runColor) {
                            run++
                            if (run == 5) result += PENALTY_N1 else if (run > 5) result++
                        } else {
                            addHistory(run, history)
                            if (!runColor) result += countPatterns(history) * PENALTY_N3
                            runColor = c
                            run = 1
                        }
                    }
                    result += terminateAndCount(runColor, run, history) * PENALTY_N3
                }
            }
            for (y in 0 until size - 1) for (x in 0 until size - 1) {
                val c = modules[y][x]
                if (c == modules[y][x + 1] && c == modules[y + 1][x] && c == modules[y + 1][x + 1]) result += PENALTY_N2
            }
            var dark = 0
            for (row in modules) for (c in row) if (c) dark++
            val total = size * size
            val k = (kotlin.math.abs(dark * 20 - total * 10) + total - 1) / total - 1
            return result + k * PENALTY_N4
        }

        private fun countPatterns(h: IntArray): Int {
            val n = h[1]
            val core = n > 0 && h[2] == n && h[3] == n * 3 && h[4] == n && h[5] == n
            return (if (core && h[0] >= n * 4 && h[6] >= n) 1 else 0) + (if (core && h[6] >= n * 4 && h[0] >= n) 1 else 0)
        }

        private fun terminateAndCount(color: Boolean, runIn: Int, h: IntArray): Int {
            var run = runIn
            if (color) { addHistory(run, h); run = 0 }
            run += size
            addHistory(run, h)
            return countPatterns(h)
        }

        private fun addHistory(runIn: Int, h: IntArray) {
            var run = runIn
            if (h[0] == 0) run += size
            System.arraycopy(h, 0, h, 1, h.size - 1)
            h[0] = run
        }

        private fun alignmentPositions(): IntArray {
            if (version == 1) return IntArray(0)
            val numAlign = version / 7 + 2
            val step = (version * 8 + numAlign * 3 + 5) / (numAlign * 4 - 4) * 2
            val result = IntArray(numAlign)
            result[0] = 6
            var pos = size - 7
            for (i in numAlign - 1 downTo 1) { result[i] = pos; pos -= step }
            return result
        }
    }

    private fun bit(x: Int, i: Int) = ((x ushr i) and 1) != 0

    private fun numRawDataModules(ver: Int): Int {
        val size = ver * 4 + 17
        var result = size * size
        result -= 8 * 8 * 3
        result -= 15 * 2 + 1
        result -= (size - 16) * 2
        if (ver >= 2) {
            val numAlign = ver / 7 + 2
            result -= (numAlign - 1) * (numAlign - 1) * 25
            result -= (numAlign - 2) * 2 * 20
            if (ver >= 7) result -= 6 * 3 * 2
        }
        return result
    }

    internal fun numDataCodewords(ver: Int, ecc: QrEcc): Int =
        numRawDataModules(ver) / 8 - ECC_CODEWORDS_PER_BLOCK[ecc.ordinal][ver] * NUM_ERROR_CORRECTION_BLOCKS[ecc.ordinal][ver]

    private fun rsDivisor(degree: Int): ByteArray {
        val result = ByteArray(degree)
        result[degree - 1] = 1
        var root = 1
        for (i in 0 until degree) {
            for (j in result.indices) {
                var v = rsMultiply(result[j].toInt() and 0xFF, root)
                if (j + 1 < result.size) v = v xor (result[j + 1].toInt() and 0xFF)
                result[j] = v.toByte()
            }
            root = rsMultiply(root, 0x02)
        }
        return result
    }

    private fun rsRemainder(data: ByteArray, divisor: ByteArray): ByteArray {
        val result = ByteArray(divisor.size)
        for (b in data) {
            val factor = (b.toInt() xor result[0].toInt()) and 0xFF
            System.arraycopy(result, 1, result, 0, result.size - 1)
            result[result.size - 1] = 0
            for (i in result.indices) result[i] = (result[i].toInt() xor rsMultiply(divisor[i].toInt() and 0xFF, factor)).toByte()
        }
        return result
    }

    private fun rsMultiply(x: Int, y: Int): Int {
        var z = 0
        for (i in 7 downTo 0) {
            z = (z shl 1) xor ((z ushr 7) * 0x11D)
            z = z xor (((y ushr i) and 1) * x)
        }
        return z
    }

    private const val PENALTY_N1 = 3
    private const val PENALTY_N2 = 3
    private const val PENALTY_N3 = 40
    private const val PENALTY_N4 = 10

    // Index 0 = Platzhalter (keine Version 0)
    private val ECC_CODEWORDS_PER_BLOCK = arrayOf(
        intArrayOf(-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),  // Low
        intArrayOf(-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),  // Medium
        intArrayOf(-1, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),  // Quartile
        intArrayOf(-1, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),  // High
    )
    private val NUM_ERROR_CORRECTION_BLOCKS = arrayOf(
        intArrayOf(-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),  // Low
        intArrayOf(-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),  // Medium
        intArrayOf(-1, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),  // Quartile
        intArrayOf(-1, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),  // High
    )
}
