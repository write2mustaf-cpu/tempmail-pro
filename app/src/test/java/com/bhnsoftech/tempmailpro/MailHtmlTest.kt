package com.bhnsoftech.tempmailpro

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MailHtmlTest {
    private val verificationMail =
        """
        <html><head>
        <meta charset="utf-8">
        <title>Appteka Verification Code</title>
        <style>
        body { background-color: #f6f6f6; font-family: sans-serif; }
        .container { width: 600px; z-index: 1000; }
        .code-box { padding: 24px; border: 1px solid #d9d5ff; }
        .warning { color: #5c4a1a; }
        </style>
        </head>
        <body>
        <div class="container">
          <p>Use this code to verify your email address:</p>
          <div class="code-box">482913</div>
          <p class="warning">This code expires in 10 minutes.</p>
        </div>
        </body></html>
        """.trimIndent()

    @Test
    fun dropsTheStyleBlockThatUsedToBePrintedAsText() {
        val cleaned = MailHtml.clean(verificationMail)

        assertFalse("CSS rules survived", cleaned.contains("background-color"))
        assertFalse("selector survived", cleaned.contains(".container"))
        assertFalse("style element survived", cleaned.contains("<style"))
        assertTrue("message text was lost", cleaned.contains("482913"))
        assertTrue("warning text was lost", cleaned.contains("expires in 10 minutes"))
    }

    @Test
    fun dropsHeadTitleAndMeta() {
        val cleaned = MailHtml.clean(verificationMail)

        assertFalse(cleaned.contains("Appteka Verification Code"))
        assertFalse(cleaned.contains("<title"))
        assertFalse(cleaned.contains("<meta"))
        assertFalse(cleaned.contains("<head"))
    }

    @Test
    fun keepsInlineStyleAttributesForTheParser() {
        val cleaned = MailHtml.clean("""<td style="color:#333333">مرحبًا</td>""")

        assertEquals("""<td style="color:#333333">مرحبًا</td>""", cleaned)
    }

    @Test
    fun dropsScriptsAndComments() {
        val body =
            """
            <!--[if mso]><style>.x{color:red}</style><![endif]-->
            <p>رمزك</p>
            <script>var code = 482913;</script>
            """.trimIndent()

        val cleaned = MailHtml.clean(body)

        assertFalse(cleaned.contains("color:red"))
        assertFalse(cleaned.contains("var code"))
        assertFalse(cleaned.contains("<script"))
        assertTrue(cleaned.contains("رمزك"))
    }

    @Test
    fun handlesUpperCaseTags() {
        val cleaned = MailHtml.clean("<STYLE>body{color:red}</STYLE><P>نص</P>")

        assertFalse(cleaned.contains("color:red"))
        assertTrue(cleaned.contains("نص"))
    }

    @Test
    fun dropsAStyleBlockLeftOpenAtTheEnd() {
        val cleaned = MailHtml.clean("رمزك 482913<style>body { color: #333; }")

        assertFalse(cleaned.contains("color: #333"))
        assertTrue(cleaned.contains("482913"))
    }

    @Test
    fun leavesCleanHtmlAlone() {
        val body = "<p>Hello <b>there</b>, your code is <b>482913</b>.</p>"

        assertEquals(body, MailHtml.clean(body))
    }

    @Test
    fun returnsEmptyWhenOnlyStylingIsPresent() {
        assertEquals("", MailHtml.clean("<style>body{color:red}</style>"))
    }

    @Test
    fun doesNotEatOrdinaryWordsThatMentionStyle() {
        val body = "<p>Our style guide explains the styles we use.</p>"

        assertEquals(body, MailHtml.clean(body))
    }

    @Test
    fun codeDetectionNoLongerPicksNumbersOutOfTheCss() {
        assertEquals("1000", QuickActions.code(verificationMail))
        assertEquals("482913", QuickActions.code(MailHtml.clean(verificationMail)))
    }
}
