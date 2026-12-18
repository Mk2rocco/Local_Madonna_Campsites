import unittest

import theme


def colours(img):
    return {img.getpixel((x, y)) for x in range(img.width) for y in range(img.height)}


class ThemeTests(unittest.TestCase):
    def footer(self, **kwargs):
        img = theme.new_canvas(800, 480)
        theme.draw_footer(theme.drawer(img), width=800, height=480,
                          left_text='Pulled: 12:00', **kwargs)
        return theme.finalize(img).crop((400, 440, 800, 480))

    def test_advisory_badge_is_red_only_when_active(self):
        self.assertIn(theme.RED, colours(self.footer(advisories=['Wind Advisory'])))
        self.assertNotIn(theme.RED, colours(self.footer(advisories=[])))
        self.assertIn(theme.YELLOW, colours(self.footer(advisories=[], advisory_error=True)))

    def test_output_uses_only_panel_inks(self):
        img = theme.new_canvas(800, 480)
        d = theme.drawer(img)
        theme.draw_header(d, 800, 'Uvas Canyon Reservations', detail='6/23 reserved')
        d.text((40, 200), 'Smoothed text', font=theme.font(30), fill=(90, 90, 90))
        self.assertLessEqual(colours(theme.finalize(img)), set(theme.PALETTE))

    def test_status_colours(self):
        self.assertEqual(theme.status_color('Vacant'), theme.GREEN)
        self.assertEqual(theme.status_color('closed'), theme.RED)
        self.assertEqual(theme.status_color('Reserved'), theme.BLACK)


if __name__ == '__main__':
    unittest.main()
