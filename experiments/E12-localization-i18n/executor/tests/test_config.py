"""The conditions file and the expected-outcomes file agree, and the configuration check refuses an inconsistent pair (DRAFT, operation OP-PREP-E12)."""
import copy
import unittest

import fixtures as fx
from executor import config


class ConfigTests(unittest.TestCase):
    def test_the_real_files_pass_the_check(self):
        config.check(fx.CFG, fx.EXP)

    def test_ten_conditions_five_markets_two_surfaces_n_50(self):
        ids = [c['condition_id'] for c in fx.CFG['conditions']]
        self.assertEqual(len(ids), 10)
        self.assertEqual(sorted(ids), sorted(f'E12-SUT01-{s}-{m}' for s in ('API', 'WEB') for m in config.MARKETS))
        self.assertEqual((fx.CFG['n_per_condition'], fx.CFG['executions_total']), (50, 500))
        self.assertEqual({c['account'] for c in fx.CFG['conditions']}, {config.ACCOUNT})
        self.assertEqual({c['sut_id'] for c in fx.CFG['conditions']}, {'SUT-01'})

    def test_the_manifest_values_of_the_conditions_are_schema_values(self):
        for c in fx.CFG['conditions']:
            self.assertIn(c['behavior_class'], fx.CFG['behavior_class_values'], c['condition_id'])
            self.assertTrue(all(e.startswith('SUT01-EV-') for e in c['related_evidence_ids']))

    def test_the_browser_context_is_the_one_of_decision_e12_d_13(self):
        self.assertEqual(fx.CFG['viewport'], config.VIEWPORT)
        self.assertEqual(fx.CFG['browser_context'], {'locale': config.BROWSER_LOCALE, 'timezone': config.TIMEZONE})

    def test_the_expected_table_is_complete(self):
        self.assertEqual(sorted(fx.EXP['api_text_by_language']), sorted(config.LANGS))
        for lang, items in fx.EXP['api_text_by_language'].items():
            self.assertEqual(sorted(items), list(fx.PIDS), lang)
            self.assertTrue(all(v['name'] and v['description'] for v in items.values()), lang)
        for m in config.MARKETS:
            em = fx.EXP['markets'][m]
            self.assertEqual(sorted(em['api_catalog_no_language_header']['prices']), list(fx.PIDS))
            self.assertEqual(em['api_catalog_no_language_header']['language'], 'en')  # E12-D-17: the route default is English for every market
            self.assertEqual(sorted(em['web_expected_default_language']['item_names']), list(fx.PIDS))
        self.assertEqual(sorted(fx.EXP['markets']['CH']['web_expected_after_toggle_fr']['item_names']), list(fx.PIDS))

    def test_a_pair_that_disagrees_is_refused(self):
        for mutate in (lambda c, e: c['conditions'][0].update(currency='EUR'),
                       lambda c, e: c['conditions'][0].update(predicates=['A0']),
                       lambda c, e: c['conditions'][1].update(condition_id=c['conditions'][0]['condition_id']),
                       lambda c, e: c['conditions'][0].update(surface='mobile'),
                       lambda c, e: c['conditions'][0].update(market='XX'),
                       lambda c, e: e.update(pin='0' * 40),
                       lambda c, e: c.update(campaign_id='E11-security')):
            cfg, exp = copy.deepcopy(fx.CFG), copy.deepcopy(fx.EXP)
            mutate(cfg, exp)
            with self.assertRaises(config.ConfigError):
                config.check(cfg, exp)

    def test_an_unknown_condition_is_refused(self):
        with self.assertRaises(config.ConfigError):
            config.condition(fx.CFG, 'E12-SUT02-WEB-MX')


if __name__ == '__main__':
    unittest.main(verbosity=2)
