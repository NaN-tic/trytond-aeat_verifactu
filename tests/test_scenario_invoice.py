from proteus import Model
from decimal import Decimal
import unittest
from trytond.tests.test_tryton import drop_db
from trytond.modules.account_es.tests.tools import activate_es_modules
from trytond.exceptions import UserWarning
from tools import setup

class Test(unittest.TestCase):

    def setUp(self):
        drop_db()
        super().setUp()

    def tearDown(self):
        drop_db()
        super().tearDown()

    def test(self):
        # Activate aeat_verifactu module
        activate_es_modules(['aeat_verifactu'])

        vars = setup()

        # Create party
        party = vars.party
        party.name = 'Party'
        party.save()

        # Create product
        ProductUom = Model.get('product.uom')
        unit, = ProductUom.find([('name', '=', 'Unit')])
        ProductTemplate = Model.get('product.template')
        template = ProductTemplate()
        template.name = 'product'
        template.default_uom = unit
        template.type = 'service'
        template.list_price = Decimal('20')
        template.account_category = vars.account_category
        template.save()
        product, = template.products

        # Create payment term
        PaymentTerm = Model.get('account.invoice.payment_term')
        payment_term = PaymentTerm(name='Term')
        line = payment_term.lines.new(type='percent', ratio=Decimal('.5'))
        line.relativedeltas.new(days=20)
        line = payment_term.lines.new(type='remainder')
        line.relativedeltas.new(days=40)
        payment_term.save()

        # Create invoice
        Invoice = Model.get('account.invoice')
        Journal = Model.get('account.journal')
        invoice = Invoice()
        invoice.party = party
        invoice.payment_term = payment_term
        invoice.type = 'out'

        # Add line
        line = invoice.lines.new()
        line.product = product
        line.account = vars.accounts['revenue']
        line.description = 'Test'
        line.quantity = 1
        line.unit_price = Decimal('10.0000')

        invoice.save()

        # Check verifactu fields
        self.assertEqual(invoice.is_verifactu, True)
        self.assertEqual(invoice.verifactu_operation_key, None)
        self.assertEqual(invoice.verifactu_state, None)
        self.assertEqual(invoice.verifactu_to_send, False)

        invoice._config.skip_warning = True
        invoice.click('post')
        invoice._config.skip_warning = False
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(invoice.is_verifactu, True)
        self.assertEqual(invoice.verifactu_operation_key, 'F1')
        self.assertTrue(invoice.aeat_qr_url)
        self.assertEqual(invoice.verifactu_to_send, True)
        invoices_to_send = Invoice.find([('verifactu_to_send', '=', True)])
        self.assertIn(invoice, invoices_to_send)
        invoices_not_to_send = Invoice.find([('verifactu_to_send', '=', False)])
        self.assertNotIn(invoice, invoices_not_to_send)

        revenue_journal, = Journal.find([('type', '=', 'revenue')], limit=1)
        revenue_journal.exclude_verifactu = True
        revenue_journal.save()

        blocked_invoice = Invoice()
        blocked_invoice.party = party
        blocked_invoice.payment_term = payment_term
        blocked_invoice.type = 'out'
        blocked_invoice.journal = revenue_journal

        line = blocked_invoice.lines.new()
        line.product = product
        line.account = vars.accounts['revenue']
        line.description = 'Blocked'
        line.quantity = 1
        line.unit_price = Decimal('10.0000')

        blocked_invoice.save()
        self.assertEqual(blocked_invoice.is_verifactu, False)
        self.assertEqual(blocked_invoice.verifactu_to_send, False)

        blocked_invoice._config.skip_warning = True
        blocked_invoice.click('post')
        blocked_invoice._config.skip_warning = False
        self.assertEqual(blocked_invoice.state, 'posted')
        self.assertEqual(blocked_invoice.is_verifactu, False)
        self.assertEqual(blocked_invoice.verifactu_operation_key, None)
        self.assertFalse(blocked_invoice.aeat_qr_url)
        self.assertEqual(blocked_invoice.verifactu_to_send, False)

        vars.fiscalyear.es_verifactu_send_invoices = False
        with self.assertRaises(UserWarning):
            vars.fiscalyear.save()
