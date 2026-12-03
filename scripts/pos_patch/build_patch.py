"""Builds point-of-sale.bundle.patched.js from point-of-sale.bundle.original.js.
Writes IN PLACE (keeps the file's identity) so the mounted copy in the containers sees the change at once.
Each patch is an exact, single-occurrence replacement; the build stops if the original does not match."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ORIG = os.path.join(HERE, "point-of-sale.bundle.original.js")
OUT = os.path.join(HERE, "point-of-sale.bundle.patched.js")
MARKER = "/* ZUNKIREE-POS-PATCH v2 */"

# v2 (Task 21b): both boxes carry a fieldname: Frappe's tooltip text is __(df.fieldname) and printed 'undefined' next to them.
# v1: the stock screen (ERPNext v16.61) has NO Remark box (toggle_remarks_control is dead code: this.$remarks is never set).
# Add a "Remark" text box under the payment methods; what staff type is written to the invoice's `remarks`.
REMARK_METHOD = (
    'zk_remark_box(){let a=this;if(!this.remark_control){'
    'this.remark_control=frappe.ui.form.make_control({df:{label:__("Remark"),fieldname:"zk_remark",fieldtype:"Data",placeholder:__("Remark (printed on the bill)")},'
    'parent:this.$component.find(".zunkiree-remark"),render_input:!0});'
    'let b=()=>{let c=a.events.get_frm(),d=a.remark_control.get_value()||"";(c.doc.remarks||"")!==d&&c.set_value("remarks",d)};'
    'this.remark_control.$input.on("input change",b);'
    'this.doctor_control=frappe.ui.form.make_control({df:{label:__("Prescribed by"),fieldname:"zk_doctor",fieldtype:"Link",options:"Doctor",placeholder:__("Doctor (optional)"),'
    'onchange:()=>{let c=a.events.get_frm(),d=a.doctor_control.get_value()||"";(c.doc.custom_prescribed_by||"")!==d&&c.set_value("custom_prescribed_by",d)}},'
    'parent:this.$component.find(".zunkiree-doctor"),render_input:!0})}'
    'let e=this.events.get_frm().doc.remarks;this.remark_control.set_value(e&&e!=="No Remarks"?e:"");'
    'this.doctor_control.set_value(this.events.get_frm().doc.custom_prescribed_by||"")}'
)
RULE = open(os.path.join(HERE, "credit_rule.js"), encoding="utf-8").read().strip()
# v1 (credit): a sale with anything unpaid needs a real customer with a phone number (Walk-in must pay in full). Same rule text as the desk Client Script.
CREDIT_METHOD = (
    'zk_credit_check(done){' + RULE + '\n'
    'let d=this.events.get_frm().doc,u=flt(cint(frappe.sys_defaults.disable_rounded_total)?d.grand_total:d.rounded_total)-flt(d.paid_amount),'
    'show=m=>{frappe.msgprint({title:__("Credit sale not allowed"),message:__(m),indicator:"red"}),frappe.utils.play_sound("error")};'
    'if(!(u>.005)){done();return}'
    'if(!d.customer||d.customer==="Walk-in"){show(zkCreditRefusal(d.customer,u,""));return}'
    'frappe.db.get_value("Customer",d.customer,"mobile_no").then(r=>{let m=zkCreditRefusal(d.customer,u,(r.message||{}).mobile_no||"");m?show(m):done()})}'
)
PATCHES = [
    ('<div class="payment-modes"></div>', '<div class="payment-modes"></div><div class="zunkiree-remark"></div><div class="zunkiree-doctor"></div>'),
    ('render_payment_section(){this.render_payment_mode_dom(),',
     REMARK_METHOD + CREDIT_METHOD + 'render_payment_section(){this.zk_remark_box(),this.render_payment_mode_dom(),'),
    ('!this.validate_reqd_invoice_fields()||this.events.submit_invoice()',
     '!this.validate_reqd_invoice_fields()||this.zk_credit_check(()=>this.events.submit_invoice())'),
]


def build():
    s = open(ORIG, encoding="utf-8").read()
    for old, new in PATCHES:
        assert s.count(old) == 1, f"patch target not found exactly once: {old[:60]}"
        s = s.replace(old, new)
    out = MARKER + "\n" + s
    mode = "r+" if os.path.exists(OUT) else "w"
    with open(OUT, mode, encoding="utf-8") as f:
        f.seek(0); f.write(out); f.truncate()
    return len(out)


if __name__ == "__main__":
    print("built", build(), "bytes")
