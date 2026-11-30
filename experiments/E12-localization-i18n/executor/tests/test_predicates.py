"""The predicates of the E12 executor against the real expected-outcomes file (DRAFT, operation OP-PREP-E12).

Every predicate is exercised twice: a perfect observation built from the table makes it True, and one mutation of the observation makes it False.
The price normalizer is tested on the shapes ICU produces for the five locales (Arabic-Indic digits, a glyph that contains dots, the de-CH
apostrophe, JPY grouping, a narrow no-break space) and on inputs that must be refused.
"""
import copy
import unittest

import fixtures as fx
from executor import predicates as pr


class PriceNormalizerTests(unittest.TestCase):
    def ok(self, text, value, fraction):
        r = pr.parse_price_text(text)
        self.assertTrue(r['ok'], (text, r))
        self.assertAlmostEqual(r['value'], value, places=6, msg=text)
        self.assertEqual(r['fraction_digits'], fraction, text)

    def test_plain_dollar_forms(self):
        self.ok('$150.50', 150.5, 2)
        self.ok('$1,234.50', 1234.5, 2)
        self.ok('MX$ 1,234.50', 1234.5, 2)

    def test_swiss_forms(self):
        self.ok('CHF 10.16', 10.16, 2)
        self.ok('CHF 1’234.50', 1234.5, 2)
        self.ok('10,16 CHF', 10.16, 2)
        self.ok('1 234,50 CHF', 1234.5, 2)

    def test_german_form_with_dot_grouping(self):
        self.ok('1.234,50 €', 1234.5, 2)
        self.ok('1.234.567,89', 1234567.89, 2)

    def test_yen_grouping_is_not_a_decimal(self):
        self.ok('￥1,579', 1579, 0)
        self.ok('¥157,890', 157890, 0)
        self.ok('¥1,579', 1579, 0)
        self.ok('1.579', 1579, 0)  # exactly three digits after the only separator: a thousands group (the SUT formats at most two decimals)

    def test_arabic_indic_digits_and_separators(self):
        self.ok('‏١٢٫٣٤ ر.س.‏', 12.34, 2)
        self.ok('‏١٬٢٣٤٫٥٠ ر.س.‏', 1234.5, 2)

    def test_a_glyph_with_dots_before_or_after_the_number(self):
        self.ok('ر.س. 12.34', 12.34, 2)
        self.ok('12.34 ر.س.', 12.34, 2)
        self.ok('‎SAR 12.34', 12.34, 2)

    def test_fraction_digits_are_counted_not_assumed(self):
        self.ok('$10.5', 10.5, 1)
        self.ok('$10', 10, 0)
        self.ok('10,5 CHF', 10.5, 1)

    def test_refused_inputs(self):
        for text in (None, '', '   ', 'free', 'from 10.00 to 20.00', 42):
            r = pr.parse_price_text(text)
            self.assertFalse(r['ok'], text)
            self.assertIsNone(r['value'])
            self.assertTrue(r['reason'])

    def test_decimals_are_never_taken_from_the_expected_value(self):
        # the parser has no parameter for the expected decimal places
        import inspect
        self.assertEqual(list(inspect.signature(pr.parse_price_text).parameters), ['text'])


class ApiPredicateTests(unittest.TestCase):
    def evaluate(self, c, o):
        return pr.evaluate_api(c, o, fx.EXP)

    def test_every_api_condition_is_observed_on_a_perfect_observation(self):
        for c in fx.conditions('api'):
            res = self.evaluate(c, fx.perfect_api_observations(c))
            self.assertEqual([r['id'] for r in res], c['predicates'])
            self.assertTrue(all(r['result'] is True for r in res), (c['condition_id'], [r for r in res if r['result'] is not True]))

    def test_a0_notices_a_changed_field_a_missing_market_and_a_bad_status(self):
        c = fx.condition('E12-SUT01-API-JP')
        o = fx.perfect_api_observations(c)
        o['A0']['body'][[e['code'] for e in o['A0']['body']].index('JP')]['currency_symbol'] = '$'
        r = self.evaluate(c, o)[0]
        self.assertFalse(r['result'])
        self.assertIn('currency_symbol', r['detail']['mismatches'])
        o = fx.perfect_api_observations(c)
        o['A0']['body'] = [e for e in o['A0']['body'] if e['code'] != 'JP']
        self.assertFalse(self.evaluate(c, o)[0]['result'])
        o = fx.perfect_api_observations(c)
        o['A0'] = fx.obs(500, None)
        self.assertFalse(self.evaluate(c, o)[0]['result'])

    def test_a1_expects_english_for_every_market(self):
        c = fx.condition('E12-SUT01-API-JP')
        o = fx.perfect_api_observations(c)
        o['A1']['body'] = fx.perfect_catalog('JP', 'ja')  # the market default language where the route default is English
        r = self.evaluate(c, o)[1]
        self.assertEqual(r['id'], 'A1')
        self.assertFalse(r['result'])
        self.assertTrue(any('name' in m or 'description' in m for m in r['detail']['mismatches']))

    def test_a2_expects_the_market_language(self):
        c = fx.condition('E12-SUT01-API-MX')
        o = fx.perfect_api_observations(c)
        o['A2']['body'] = fx.perfect_catalog('MX', 'en')
        self.assertFalse(self.evaluate(c, o)[2]['result'])

    def test_prices_decimals_and_currency_are_checked(self):
        c = fx.condition('E12-SUT01-API-US')
        o = fx.perfect_api_observations(c)
        o['A2']['body']['pizzas'][0]['price'] += 0.01
        self.assertFalse(self.evaluate(c, o)[2]['result'])
        o = fx.perfect_api_observations(c)
        o['A1']['body']['pizzas'][3]['currency'] = 'MXN'
        self.assertFalse(self.evaluate(c, o)[1]['result'])
        o = fx.perfect_api_observations(c)
        o['A1']['body']['currency'] = 'EUR'
        self.assertFalse(self.evaluate(c, o)[1]['result'])

    def test_a_missing_or_duplicated_item_fails(self):
        c = fx.condition('E12-SUT01-API-US')
        o = fx.perfect_api_observations(c)
        del o['A1']['body']['pizzas'][5]
        self.assertFalse(self.evaluate(c, o)[1]['result'])
        o = fx.perfect_api_observations(c)
        o['A1']['body']['pizzas'].append(copy.deepcopy(o['A1']['body']['pizzas'][0]))
        self.assertFalse(self.evaluate(c, o)[1]['result'])

    def test_a_transport_failure_is_a_false_predicate_not_an_exception(self):
        c = fx.condition('E12-SUT01-API-US')
        o = fx.perfect_api_observations(c)
        o['A1'] = {'status': None, 'body': None, 'error': 'URLError: refused', 'evidence': None}
        r = self.evaluate(c, o)[1]
        self.assertFalse(r['result'])
        self.assertIn('status None', r['detail']['reason'])

    def test_a3_reads_the_names_that_differ_and_all_descriptions(self):
        c = fx.condition('E12-SUT01-API-CH')
        self.assertIn('A3', c['predicates'])
        o = fx.perfect_api_observations(c)
        self.assertTrue(self.evaluate(c, o)[3]['result'])
        o['A3']['body'] = fx.perfect_catalog('CH', 'de')  # German where French is expected
        self.assertFalse(self.evaluate(c, o)[3]['result'])
        o = fx.perfect_api_observations(c)
        differing = [p for p, v in fx.EXP['ch_de_fr_differing_items'].items() if v['name_differs']]
        self.assertEqual(len(differing), 6)
        idx = fx.PIDS.index(differing[0])
        o['A3']['body']['pizzas'][idx]['name'] = fx.EXP['api_text_by_language']['de'][differing[0]]['name']
        self.assertFalse(self.evaluate(c, o)[3]['result'])

    def test_a3_does_not_judge_a_name_that_is_the_same_in_german_and_french(self):
        c = fx.condition('E12-SUT01-API-CH')
        same = [p for p, v in fx.EXP['ch_de_fr_differing_items'].items() if not v['name_differs']][0]
        o = fx.perfect_api_observations(c)
        o['A3']['body']['pizzas'][fx.PIDS.index(same)]['name'] = 'anything'
        self.assertTrue(self.evaluate(c, o)[3]['result'])

    def test_only_ch_has_a3(self):
        self.assertEqual([c['market'] for c in fx.conditions('api') if 'A3' in c['predicates']], ['CH'])


class WebPredicateTests(unittest.TestCase):
    def evaluate(self, c, facts):
        return pr.evaluate_web(c, facts, fx.EXP)

    def test_every_web_condition_is_observed_on_perfect_facts(self):
        for c in fx.conditions('web'):
            res = self.evaluate(c, fx.perfect_web_facts(c))
            self.assertEqual([r['id'] for r in res], c['predicates'])
            self.assertTrue(all(r['result'] is True for r in res), (c['condition_id'], [r for r in res if r['result'] is not True]))

    def test_each_predicate_notices_its_own_mutation(self):
        c = fx.condition('E12-SUT01-WEB-SA')
        cases = {
            'P-LANG': lambda f: f.update(html_lang='en'),
            'P-DIR': lambda f: f.update(html_dir='ltr'),
            'P-NAV': lambda f: f['nav_labels'].update(checkout='Checkout'),
            'P-NAMES': lambda f: f['item_names'].pop('p07'),
            'P-PRICE': lambda f: f['item_prices'].update(p02='١٢٫٣٤'),
            'P-CHECKOUT': lambda f: f['checkout_labels'].update({'label-colonia': 'Colonia'}),
        }
        for pid, mutate in cases.items():
            f = fx.perfect_web_facts(c)
            mutate(f)
            res = {r['id']: r['result'] for r in self.evaluate(c, f)}
            self.assertFalse(res[pid], pid)
            self.assertTrue(all(v for k, v in res.items() if k != pid), (pid, res))

    def test_sa_is_rtl_and_the_others_are_ltr(self):
        for c in fx.conditions('web'):
            self.assertEqual(fx.perfect_web_facts(c)['html_dir'], 'rtl' if c['market'] == 'SA' else 'ltr')

    def test_price_value_and_fraction_digits_both_count(self):
        c = fx.condition('E12-SUT01-WEB-US')
        f = fx.perfect_web_facts(c)
        f['item_prices']['p01'] = f['item_prices']['p01'][:-1]  # '$13.8' or similar: one fraction digit
        res = [r for r in self.evaluate(c, f) if r['id'] == 'P-PRICE'][0]
        self.assertFalse(res['result'])
        f = fx.perfect_web_facts(c)
        f['item_prices']['p01'] = '$99.99'
        self.assertFalse([r for r in self.evaluate(c, f) if r['id'] == 'P-PRICE'][0]['result'])

    def test_price_glyph_is_recorded_and_not_asserted(self):
        c = fx.condition('E12-SUT01-WEB-CH')
        f = fx.perfect_web_facts(c)
        f['item_prices'] = {p: t.replace('CHF', 'Fr.') for p, t in f['item_prices'].items()}  # another glyph, same numbers
        res = [r for r in self.evaluate(c, f) if r['id'] == 'P-PRICE'][0]
        self.assertTrue(res['result'])
        self.assertIn('Fr.', res['detail']['parsed']['p01']['raw'])

    def test_checkout_label_ids_of_another_market_make_p_checkout_fail(self):
        c = fx.condition('E12-SUT01-WEB-MX')
        f = fx.perfect_web_facts(c)
        f['checkout_labels']['label-district'] = 'Hay'
        self.assertFalse([r for r in self.evaluate(c, f) if r['id'] == 'P-CHECKOUT'][0]['result'])

    def test_a_missing_checkout_label_fails(self):
        c = fx.condition('E12-SUT01-WEB-JP')
        f = fx.perfect_web_facts(c)
        f['checkout_labels'] = {}
        self.assertFalse([r for r in self.evaluate(c, f) if r['id'] == 'P-CHECKOUT'][0]['result'])

    def test_p_toggle_needs_the_french_values(self):
        c = fx.condition('E12-SUT01-WEB-CH')
        self.assertIn('P-TOGGLE', c['predicates'])
        f = fx.perfect_web_facts(c)
        f['toggle']['html_lang'] = 'de'
        self.assertFalse([r for r in self.evaluate(c, f) if r['id'] == 'P-TOGGLE'][0]['result'])
        f = fx.perfect_web_facts(c)
        f['toggle']['item_names']['p03'] = fx.EXP['api_text_by_language']['de']['p03']['name']
        self.assertFalse([r for r in self.evaluate(c, f) if r['id'] == 'P-TOGGLE'][0]['result'])
        f = fx.perfect_web_facts(c)
        f['toggle'] = None
        self.assertFalse([r for r in self.evaluate(c, f) if r['id'] == 'P-TOGGLE'][0]['result'])

    def test_empty_facts_give_false_predicates_never_an_exception(self):
        for c in fx.conditions('web'):
            res = self.evaluate(c, {})
            self.assertEqual(len(res), len(c['predicates']))
            self.assertTrue(all(r['result'] is False for r in res), c['condition_id'])

    def test_unknown_predicates_are_refused(self):
        with self.assertRaises(ValueError):
            pr.evaluate_web({'market': 'MX', 'predicates': ['P-NOPE']}, {}, fx.EXP)
        with self.assertRaises(ValueError):
            pr.evaluate_api({'market': 'MX', 'predicates': ['A9']}, {}, fx.EXP)


if __name__ == '__main__':
    unittest.main(verbosity=2)
