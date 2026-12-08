from datetime import datetime, date
import pandas as pd
import streamlit as st
from supabase import create_client, Client

WHOLE = "Whole Chicken (Unprocessed)"
SELLABLE_PRODUCTS = [
    "Chicken Meat / Curry Cut", "Boneless Chicken", "Chicken Liver",
    "Chicken Feet", "Chicken Skin", "Other By-product"
]

st.set_page_config(page_title="Sahil Chicken Shop", page_icon="🐔", layout="wide")


@st.cache_resource
def get_supabase() -> Client:
    """Connect using a server-side key stored in Streamlit secrets."""
    url = st.secrets["SUPABASE_URL"]
    key = st.secrets["SUPABASE_SECRET_KEY"]
    return create_client(url, key)


try:
    sb = get_supabase()
except Exception as exc:
    st.error("Supabase connection details are missing or invalid.")
    st.info(
        "Add SUPABASE_URL and SUPABASE_SECRET_KEY in Streamlit Cloud → "
        "App settings → Secrets. Do not paste the secret key into app.py or GitHub."
    )
    st.stop()


def rows(table, columns="*"):
    return sb.table(table).select(columns).execute().data or []


def df_from(table, columns="*", order_by="id", descending=True, limit=None):
    q = sb.table(table).select(columns)
    if order_by:
        q = q.order(order_by, desc=descending)
    if limit:
        q = q.limit(limit)
    data = q.execute().data or []
    return pd.DataFrame(data)


def money(value):
    return f"₹{float(value or 0):,.2f}"


def product_row(name):
    data = sb.table("products").select(
        "id,name,stock_kg,avg_cost_per_kg,selling_price_per_kg"
    ).eq("name", name).limit(1).execute().data
    if not data:
        return None
    return data[0]


def ensure_products():
    # Safe to run each time: product names are unique, existing stock/prices stay unchanged.
    for name in [WHOLE] + SELLABLE_PRODUCTS:
        sb.table("products").upsert(
            {"name": name}, on_conflict="name", ignore_duplicates=True
        ).execute()


try:
    ensure_products()
except Exception as exc:
    st.error("Could not read or initialize the Supabase products table.")
    st.warning(
        "Check that the six tables and their columns exist, and that the "
        "SUPABASE_SECRET_KEY is correct. Technical detail: " + str(exc)
    )
    st.stop()


st.title("🐔 SAHIL CHICKEN SHOP")
st.caption("Billing • Inventory • Sales • Profit Management")

with st.sidebar:
    st.header("Navigation")
    page = st.radio(
        "Open section",
        ["Dashboard", "New Bill", "Purchase Stock", "Cutting & Cleaning",
         "Inventory & Prices", "Expenses", "Reports"]
    )
    st.divider()
    st.caption(
        "Amounts are in INR (₹). Weight is recorded in KG; "
        "500 g = 0.5 kg."
    )

if page == "Dashboard":
    today = date.today().isoformat()
    invoices_today = df_from("invoices", order_by=None)
    purchases_today = df_from("purchases", order_by=None)
    expenses_today = df_from("expenses", order_by=None)

    if not invoices_today.empty:
        invoices_today = invoices_today[
            invoices_today["bill_date"].astype(str).str[:10] == today
        ]
    if not purchases_today.empty:
        purchases_today = purchases_today[
            purchases_today["purchase_date"].astype(str).str[:10] == today
        ]
    if not expenses_today.empty:
        expenses_today = expenses_today[
            expenses_today["expense_date"].astype(str).str[:10] == today
        ]

    sales = invoices_today["total"].sum() if not invoices_today.empty else 0
    purchases = purchases_today["total_cost"].sum() if not purchases_today.empty else 0
    expenses = expenses_today["amount"].sum() if not expenses_today.empty else 0

    item_rows = rows("invoice_items")
    invoice_ids = set(invoices_today["id"].tolist()) if not invoices_today.empty else set()
    kg_sold = sum(float(x.get("qty_kg") or 0) for x in item_rows
                  if x.get("invoice_id") in invoice_ids)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Today's sales", money(sales))
    c2.metric("Today's quantity sold", f"{kg_sold:.3f} KG")
    c3.metric("Today's purchases", money(purchases))
    c4.metric("Today's expenses", money(expenses))
    st.subheader("Current stock")
    stock = df_from(
        "products",
        "name,stock_kg,selling_price_per_kg",
        order_by="name",
        descending=False
    )
    if not stock.empty:
        stock = stock.rename(columns={
            "name": "Product", "stock_kg": "Stock (KG)",
            "selling_price_per_kg": "Selling price / KG"
        })
        st.dataframe(stock, use_container_width=True, hide_index=True)
    st.info(
        "Record supplier purchases first, then use Cutting & Cleaning "
        "to convert whole-chicken stock into sellable products."
    )

elif page == "Purchase Stock":
    st.subheader("📦 Purchase whole chicken")
    with st.form("purchase_form"):
        supplier = st.text_input("Supplier name")
        d = st.date_input("Purchase date", date.today())
        weight = st.number_input("Purchased weight (KG)", min_value=0.001, value=50.0, step=0.5)
        rate = st.number_input("Purchase rate (₹ per KG)", min_value=0.0, value=150.0, step=1.0)
        total = weight * rate
        st.metric("Total purchase cost", money(total))
        submitted = st.form_submit_button("Save purchase", type="primary")

    if submitted:
        if rate <= 0:
            st.error("Enter a purchase rate greater than zero.")
        else:
            try:
                p = product_row(WHOLE)
                old_qty = float(p["stock_kg"] or 0)
                old_cost = float(p["avg_cost_per_kg"] or 0)
                new_qty = old_qty + weight
                new_avg = ((old_qty * old_cost) + total) / new_qty
                sb.table("products").update({
                    "stock_kg": new_qty, "avg_cost_per_kg": new_avg
                }).eq("name", WHOLE).execute()
                sb.table("purchases").insert({
                    "supplier": supplier, "purchase_date": d.isoformat(),
                    "weight_kg": weight, "rate_per_kg": rate, "total_cost": total
                }).execute()
                st.success(f"Purchase saved. Added {weight:.3f} KG to unprocessed stock.")
            except Exception as exc:
                st.error(f"Could not save purchase: {exc}")

    st.subheader("Recent purchases")
    purchase_df = df_from(
        "purchases",
        "purchase_date,supplier,weight_kg,rate_per_kg,total_cost",
        limit=30
    )
    if not purchase_df.empty:
        purchase_df.columns = ["Date", "Supplier", "Weight KG", "Rate/KG", "Total"]
    st.dataframe(purchase_df, use_container_width=True, hide_index=True)

elif page == "Cutting & Cleaning":
    st.subheader("🔪 Cutting & cleaning / stock conversion")
    whole = product_row(WHOLE)
    whole_qty = float(whole["stock_kg"] or 0)
    whole_cost = float(whole["avg_cost_per_kg"] or 0)
    st.metric("Available unprocessed whole chicken", f"{whole_qty:.3f} KG")

    with st.form("processing_form"):
        d = st.date_input("Processing date", date.today())
        input_kg = st.number_input(
            "Whole chicken sent for cutting (KG)", min_value=0.001,
            max_value=max(whole_qty, 0.001),
            value=min(10.0, max(whole_qty, 0.001)), step=0.5
        )
        st.markdown("**Sellable output weights**")
        meat = st.number_input("Chicken meat / curry cut (KG)", min_value=0.0, value=0.0, step=0.5)
        boneless = st.number_input("Boneless chicken (KG)", min_value=0.0, value=0.0, step=0.5)
        liver = st.number_input("Liver (KG)", min_value=0.0, value=0.0, step=0.1)
        feet = st.number_input("Feet (KG)", min_value=0.0, value=0.0, step=0.1)
        skin = st.number_input("Skin (KG)", min_value=0.0, value=0.0, step=0.1)
        other = st.number_input("Other sellable by-products (KG)", min_value=0.0, value=0.0, step=0.1)
        output = meat + boneless + liver + feet + skin + other
        loss = input_kg - output
        st.write(f"**Total sellable output:** {output:.3f} KG  |  **Weight reduction / waste:** {loss:.3f} KG")
        submitted = st.form_submit_button("Save cutting record", type="primary")

    if submitted:
        if input_kg > whole_qty + 1e-9:
            st.error("Not enough whole-chicken stock.")
        elif output <= 0:
            st.error("Enter at least one sellable output weight.")
        elif output > input_kg + 1e-9:
            st.error("Total output cannot be greater than input weight.")
        else:
            try:
                input_cost = input_kg * whole_cost
                blended_cost = input_cost / output
                outputs = [
                    ("Chicken Meat / Curry Cut", meat), ("Boneless Chicken", boneless),
                    ("Chicken Liver", liver), ("Chicken Feet", feet),
                    ("Chicken Skin", skin), ("Other By-product", other)
                ]
                # Apply stock conversion to the existing Supabase product rows.
                sb.table("products").update({
                    "stock_kg": whole_qty - input_kg
                }).eq("name", WHOLE).execute()

                for name, qty in outputs:
                    if qty > 0:
                        p = product_row(name)
                        oldq = float(p["stock_kg"] or 0)
                        oldc = float(p["avg_cost_per_kg"] or 0)
                        newq = oldq + qty
                        newavg = ((oldq * oldc) + (qty * blended_cost)) / newq
                        sb.table("products").update({
                            "stock_kg": newq, "avg_cost_per_kg": newavg
                        }).eq("name", name).execute()

                sb.table("processing").insert({
                    "process_date": d.isoformat(), "input_kg": input_kg,
                    "output_kg": output, "loss_kg": loss,
                    "loss_percent": (loss / input_kg) * 100,
                    "input_cost": input_cost
                }).execute()
                st.success(
                    f"Saved. {loss:.3f} KG reduction "
                    f"({loss / input_kg * 100:.1f}%). "
                    f"Blended cost: {money(blended_cost)}/KG."
                )
            except Exception as exc:
                st.error(f"Could not complete stock conversion: {exc}")

    st.caption(
        "Costing note: purchase cost is spread across all sellable output by weight. "
        "This is an estimated blended cost; it does not separately value each by-product."
    )

elif page == "New Bill":
    st.subheader("🧾 Create customer bill")
    products = df_from(
        "products", "name,stock_kg,selling_price_per_kg",
        order_by="name", descending=False
    )
    products = products[
        (products["name"] != WHOLE) & (products["stock_kg"].astype(float) > 0)
    ] if not products.empty else products

    if products.empty:
        st.warning("No sellable stock available. First add a purchase and record cutting & cleaning.")
    else:
        with st.form("bill_form"):
            customer = st.text_input("Customer name (optional)")
            phone = st.text_input("Mobile number (optional)")
            payment = st.selectbox("Payment method", ["Cash", "UPI", "Card", "Credit"])
            st.markdown("**Bill items** — enter quantity in KG (500 grams = 0.5 KG).")
            lines = []
            for _, p in products.iterrows():
                a, b, c = st.columns([3, 1, 1])
                with a:
                    st.write(f"**{p['name']}** · Available {float(p['stock_kg']):.3f} KG")
                with b:
                    qty = st.number_input(
                        "Qty KG", min_value=0.0, max_value=float(p["stock_kg"]),
                        value=0.0, step=0.1, key="q_" + p["name"]
                    )
                with c:
                    rate = st.number_input(
                        "Rate ₹/KG", min_value=0.0,
                        value=float(p["selling_price_per_kg"] or 0),
                        step=5.0, key="r_" + p["name"]
                    )
                if qty > 0:
                    lines.append((p["name"], qty, rate, qty * rate, float(p["stock_kg"])))

            discount = st.number_input("Discount (₹)", min_value=0.0, value=0.0, step=5.0)
            subtotal = sum(x[3] for x in lines)
            st.metric("Bill total", money(max(0, subtotal - discount)))
            submitted = st.form_submit_button("Save bill & update stock", type="primary")

        if submitted:
            if not lines:
                st.error("Add at least one item.")
            elif discount > subtotal:
                st.error("Discount cannot be greater than subtotal.")
            else:
                try:
                    # Recheck stock immediately before saving.
                    for name, qty, rate, amount, _ in lines:
                        latest = product_row(name)
                        if not latest or qty > float(latest["stock_kg"] or 0) + 1e-9:
                            raise ValueError(f"Not enough current stock for {name}.")
                    total = subtotal - discount
                    now = datetime.now()
                    invoice_no = "SCS-" + now.strftime("%Y%m%d-%H%M%S-%f")
                    invoice = sb.table("invoices").insert({
                        "invoice_no": invoice_no,
                        "bill_date": now.isoformat(timespec="seconds"),
                        "customer": customer, "phone": phone,
                        "payment_method": payment, "subtotal": subtotal,
                        "discount": discount, "total": total
                    }).execute().data[0]
                    invoice_id = invoice["id"]
                    for name, qty, rate, amount, _ in lines:
                        sb.table("invoice_items").insert({
                            "invoice_id": invoice_id, "product": name,
                            "qty_kg": qty, "rate": rate, "amount": amount
                        }).execute()
                        latest = product_row(name)
                        sb.table("products").update({
                            "stock_kg": float(latest["stock_kg"]) - qty,
                            "selling_price_per_kg": rate
                        }).eq("name", name).execute()
                    st.success(f"Bill saved! Invoice: {invoice_no} | Total: {money(total)}")
                    st.info("Find the invoice in Reports → Invoice history.")
                except Exception as exc:
                    st.error(f"Bill could not be fully saved. Please check invoice and stock records before retrying. Details: {exc}")

elif page == "Inventory & Prices":
    st.subheader("📊 Inventory and selling prices")
    inventory = df_from("products", order_by="name", descending=False)
    for _, r in inventory.iterrows():
        with st.expander(r["name"]):
            st.write(
                f"Current stock: **{float(r['stock_kg'] or 0):.3f} KG** · "
                f"Estimated average cost: **{money(r['avg_cost_per_kg'])}/KG**"
            )
            if r["name"] != WHOLE:
                with st.form(f"price_{r['id']}"):
                    price = st.number_input(
                        "Selling price per KG (₹)", min_value=0.0,
                        value=float(r["selling_price_per_kg"] or 0), step=5.0
                    )
                    save = st.form_submit_button("Update selling price")
                if save:
                    sb.table("products").update({
                        "selling_price_per_kg": price
                    }).eq("id", int(r["id"])).execute()
                    st.success("Price updated.")
    if not inventory.empty:
        view = inventory[[
            "name", "stock_kg", "avg_cost_per_kg", "selling_price_per_kg"
        ]].rename(columns={
            "name": "Product", "stock_kg": "Stock KG",
            "avg_cost_per_kg": "Avg cost/KG",
            "selling_price_per_kg": "Selling price/KG"
        })
        st.dataframe(view, use_container_width=True, hide_index=True)
    st.caption("Record stock changes through purchase, cutting/cleaning, and billing to keep the audit trail accurate.")

elif page == "Expenses":
    st.subheader("💸 Shop expenses")
    with st.form("expense_form"):
        d = st.date_input("Expense date", date.today())
        category = st.selectbox(
            "Category",
            ["Shop rent", "Electricity", "Transport", "Packaging", "Labour", "Cleaning", "Other"]
        )
        note = st.text_input("Description")
        amount = st.number_input("Amount (₹)", min_value=0.0, value=0.0, step=10.0)
        save = st.form_submit_button("Save expense", type="primary")
    if save:
        if amount <= 0:
            st.error("Enter an amount greater than zero.")
        else:
            sb.table("expenses").insert({
                "expense_date": d.isoformat(), "category": category,
                "note": note, "amount": amount
            }).execute()
            st.success("Expense saved.")
    expense_df = df_from(
        "expenses", "expense_date,category,note,amount", limit=100
    )
    if not expense_df.empty:
        expense_df.columns = ["Date", "Category", "Description", "Amount"]
    st.dataframe(expense_df, use_container_width=True, hide_index=True)

elif page == "Reports":
    st.subheader("📈 Reports")
    start = st.date_input("From date", date.today().replace(day=1), key="report_start")
    end = st.date_input("To date", date.today(), key="report_end")
    if start > end:
        st.error("Start date must be on or before end date.")
    else:
        invoice_df = df_from("invoices", order_by=None)
        expense_df = df_from("expenses", order_by=None)
        purchase_df = df_from("purchases", order_by=None)

        def in_range(frame, col):
            if frame.empty:
                return frame
            dates = pd.to_datetime(frame[col], errors="coerce").dt.date
            return frame[(dates >= start) & (dates <= end)]

        inv_period = in_range(invoice_df, "bill_date")
        exp_period = in_range(expense_df, "expense_date")
        pur_period = in_range(purchase_df, "purchase_date")
        sales = inv_period["total"].sum() if not inv_period.empty else 0
        expenses = exp_period["amount"].sum() if not exp_period.empty else 0
        purchased = pur_period["total_cost"].sum() if not pur_period.empty else 0
        a, b, c = st.columns(3)
        a.metric("Sales", money(sales))
        b.metric("Expenses", money(expenses))
        c.metric("Chicken purchases", money(purchased))
        st.caption(
            "Sales minus expenses is not net profit: stock cost, cutting loss, "
            "and unsold inventory also matter."
        )

    st.markdown("### Invoice history")
    inv = df_from("invoices", order_by="id")
    if not inv.empty:
        inv = inv[[
            "invoice_no", "bill_date", "customer", "payment_method",
            "subtotal", "discount", "total"
        ]].rename(columns={
            "invoice_no": "Invoice", "bill_date": "Date",
            "customer": "Customer", "payment_method": "Payment",
            "subtotal": "Subtotal", "discount": "Discount", "total": "Total"
        })
    st.dataframe(inv, use_container_width=True, hide_index=True)
    if not inv.empty:
        st.download_button(
            "Download invoice history CSV", inv.to_csv(index=False).encode("utf-8"),
            "sahil_chicken_invoices.csv", "text/csv"
        )

    st.markdown("### Sales item details")
    items = df_from("invoice_items", order_by="id")
    invoice_lookup = {
        x["id"]: x for x in rows("invoices", "id,invoice_no,bill_date,customer")
    }
    if not items.empty:
        items["Invoice"] = items["invoice_id"].map(
            lambda x: invoice_lookup.get(x, {}).get("invoice_no", "")
        )
        items["Date"] = items["invoice_id"].map(
            lambda x: invoice_lookup.get(x, {}).get("bill_date", "")
        )
        items["Customer"] = items["invoice_id"].map(
            lambda x: invoice_lookup.get(x, {}).get("customer", "")
        )
        items = items[[
            "Invoice", "Date", "Customer", "product", "qty_kg", "rate", "amount"
        ]].rename(columns={
            "product": "Product", "qty_kg": "Quantity KG",
            "rate": "Rate/KG", "amount": "Amount"
        })
    st.dataframe(items, use_container_width=True, hide_index=True)
    if not items.empty:
        st.download_button(
            "Download sales items CSV", items.to_csv(index=False).encode("utf-8"),
            "sahil_chicken_sales_items.csv", "text/csv"
        )

    st.markdown("### Cutting & cleaning history")
    proc = df_from("processing", order_by="id")
    if not proc.empty:
        proc = proc[[
            "process_date", "input_kg", "output_kg", "loss_kg",
            "loss_percent", "input_cost"
        ]].rename(columns={
            "process_date": "Date", "input_kg": "Input KG",
            "output_kg": "Sellable KG", "loss_kg": "Reduction KG",
            "loss_percent": "Reduction %", "input_cost": "Input cost"
        })
    st.dataframe(proc, use_container_width=True, hide_index=True)
    if not proc.empty:
        st.download_button(
            "Download cutting history CSV", proc.to_csv(index=False).encode("utf-8"),
            "sahil_chicken_cutting.csv", "text/csv"
        )

st.divider()
st.caption("SAHIL CHICKEN SHOP · Supabase cloud database")
