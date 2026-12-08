
import sqlite3
from datetime import datetime, date
import pandas as pd
import streamlit as st

DB = "sahil_chicken_shop.db"
WHOLE = "Whole Chicken (Unprocessed)"

def db():
    return sqlite3.connect(DB, check_same_thread=False)

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            stock_kg REAL NOT NULL DEFAULT 0,
            avg_cost_per_kg REAL NOT NULL DEFAULT 0,
            selling_price_per_kg REAL NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS purchases(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier TEXT, purchase_date TEXT, weight_kg REAL,
            rate_per_kg REAL, total_cost REAL
        );
        CREATE TABLE IF NOT EXISTS processing(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            process_date TEXT, input_kg REAL, output_kg REAL,
            loss_kg REAL, loss_percent REAL, input_cost REAL
        );
        CREATE TABLE IF NOT EXISTS invoices(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_no TEXT UNIQUE, bill_date TEXT, customer TEXT,
            phone TEXT, payment_method TEXT, subtotal REAL,
            discount REAL, total REAL
        );
        CREATE TABLE IF NOT EXISTS invoice_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER, product TEXT, qty_kg REAL,
            rate REAL, amount REAL
        );
        CREATE TABLE IF NOT EXISTS expenses(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_date TEXT, category TEXT, note TEXT, amount REAL
        );
        """)
        con.execute("INSERT OR IGNORE INTO products(name) VALUES (?)", (WHOLE,))
        for p in ["Chicken Meat / Curry Cut", "Boneless Chicken", "Chicken Liver",
                  "Chicken Feet", "Chicken Skin", "Other By-product"]:
            con.execute("INSERT OR IGNORE INTO products(name) VALUES (?)", (p,))

def read_df(query, params=()):
    with db() as con:
        return pd.read_sql_query(query, con, params=params)

def get_product(name):
    with db() as con:
        return con.execute("SELECT stock_kg, avg_cost_per_kg, selling_price_per_kg FROM products WHERE name=?", (name,)).fetchone()

def money(v):
    return f"₹{v:,.2f}"

st.set_page_config(page_title="Sahil Chicken Shop", page_icon="🐔", layout="wide")
init_db()

st.title("🐔 SAHIL CHICKEN SHOP")
st.caption("Billing • Inventory • Sales • Profit Management")

with st.sidebar:
    st.header("Navigation")
    page = st.radio("Open section", ["Dashboard", "New Bill", "Purchase Stock",
                                    "Cutting & Cleaning", "Inventory & Prices",
                                    "Expenses", "Reports"])
    st.divider()
    st.caption("Amounts are in INR (₹). Weight is recorded in KG; grams can be entered as decimals (500 g = 0.5 kg).")

if page == "Dashboard":
    today = date.today().isoformat()
    sales = read_df("SELECT COALESCE(SUM(total),0) v FROM invoices WHERE bill_date LIKE ?", (today+"%",)).iloc[0,0]
    kg = read_df("SELECT COALESCE(SUM(ii.qty_kg),0) v FROM invoice_items ii JOIN invoices i ON i.id=ii.invoice_id WHERE i.bill_date LIKE ?", (today+"%",)).iloc[0,0]
    purchases = read_df("SELECT COALESCE(SUM(total_cost),0) v FROM purchases WHERE purchase_date=?", (today,)).iloc[0,0]
    expenses = read_df("SELECT COALESCE(SUM(amount),0) v FROM expenses WHERE expense_date=?", (today,)).iloc[0,0]
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Today's sales", money(sales))
    c2.metric("Today's quantity sold", f"{kg:.3f} KG")
    c3.metric("Today's purchases", money(purchases))
    c4.metric("Today's expenses", money(expenses))
    st.subheader("Current stock")
    stock = read_df("SELECT name AS Product, ROUND(stock_kg,3) AS 'Stock (KG)', ROUND(selling_price_per_kg,2) AS 'Selling price / KG' FROM products ORDER BY name")
    st.dataframe(stock, use_container_width=True, hide_index=True)
    st.info("For accurate stock, record each supplier purchase, then use Cutting & Cleaning to convert whole-chicken stock into sellable products.")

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
            with db() as con:
                row = con.execute("SELECT stock_kg, avg_cost_per_kg FROM products WHERE name=?", (WHOLE,)).fetchone()
                old_qty, old_cost = row
                new_qty = old_qty + weight
                new_avg = ((old_qty * old_cost) + total) / new_qty
                con.execute("UPDATE products SET stock_kg=?, avg_cost_per_kg=? WHERE name=?", (new_qty,new_avg,WHOLE))
                con.execute("INSERT INTO purchases(supplier,purchase_date,weight_kg,rate_per_kg,total_cost) VALUES(?,?,?,?,?)",
                            (supplier,d.isoformat(),weight,rate,total))
            st.success(f"Purchase saved. Added {weight:.3f} KG to unprocessed stock.")

    st.subheader("Recent purchases")
    st.dataframe(read_df("SELECT purchase_date AS Date, supplier AS Supplier, weight_kg AS 'Weight KG', rate_per_kg AS 'Rate/KG', total_cost AS Total FROM purchases ORDER BY id DESC LIMIT 30"),
                 use_container_width=True, hide_index=True)

elif page == "Cutting & Cleaning":
    st.subheader("🔪 Cutting & cleaning / stock conversion")
    st.write("Enter the usable weights obtained from the whole chicken. The app calculates reduction automatically.")
    whole_qty, whole_cost, _ = get_product(WHOLE)
    st.metric("Available unprocessed whole chicken", f"{whole_qty:.3f} KG")
    with st.form("processing_form"):
        d = st.date_input("Processing date", date.today())
        input_kg = st.number_input("Whole chicken sent for cutting (KG)", min_value=0.001, max_value=max(float(whole_qty),0.001), value=min(10.0,max(float(whole_qty),0.001)), step=0.5)
        st.markdown("**Sellable output weights**")
        meat = st.number_input("Chicken meat / curry cut (KG)", min_value=0.0, value=0.0, step=0.5)
        boneless = st.number_input("Boneless chicken (KG)", min_value=0.0, value=0.0, step=0.5)
        liver = st.number_input("Liver (KG)", min_value=0.0, value=0.0, step=0.1)
        feet = st.number_input("Feet (KG)", min_value=0.0, value=0.0, step=0.1)
        skin = st.number_input("Skin (KG)", min_value=0.0, value=0.0, step=0.1)
        other = st.number_input("Other sellable by-products (KG)", min_value=0.0, value=0.0, step=0.1)
        output = meat+boneless+liver+feet+skin+other
        loss = input_kg-output
        st.write(f"**Total sellable output:** {output:.3f} KG  |  **Weight reduction / waste:** {loss:.3f} KG")
        submitted = st.form_submit_button("Save cutting record", type="primary")
    if submitted:
        if input_kg > whole_qty + 1e-9:
            st.error("Not enough whole-chicken stock.")
        elif output <= 0:
            st.error("Enter at least one sellable output weight.")
        elif output > input_kg + 1e-9:
            st.error("Total output cannot be greater than input weight. Please check the weights.")
        else:
            input_cost = input_kg * whole_cost
            blended_cost = input_cost / output
            outputs = [( "Chicken Meat / Curry Cut",meat),("Boneless Chicken",boneless),
                       ("Chicken Liver",liver),("Chicken Feet",feet),("Chicken Skin",skin),
                       ("Other By-product",other)]
            with db() as con:
                con.execute("UPDATE products SET stock_kg=stock_kg-? WHERE name=?", (input_kg,WHOLE))
                for name,qty in outputs:
                    if qty > 0:
                        row=con.execute("SELECT stock_kg,avg_cost_per_kg FROM products WHERE name=?",(name,)).fetchone()
                        oldq,oldc=row
                        nq=oldq+qty
                        navg=((oldq*oldc)+(qty*blended_cost))/nq
                        con.execute("UPDATE products SET stock_kg=?,avg_cost_per_kg=? WHERE name=?",(nq,navg,name))
                con.execute("""INSERT INTO processing(process_date,input_kg,output_kg,loss_kg,loss_percent,input_cost)
                               VALUES(?,?,?,?,?,?)""",
                            (d.isoformat(),input_kg,output,loss,(loss/input_kg)*100,input_cost))
            st.success(f"Saved. {loss:.3f} KG reduction ({loss/input_kg*100:.1f}%). Blended cost of sellable output: {money(blended_cost)}/KG.")
    st.caption("Costing note: purchase cost is spread across all sellable output by weight. This is an estimated blended cost; it does not separately value each by-product.")

elif page == "New Bill":
    st.subheader("🧾 Create customer bill")
    products = read_df("SELECT name,stock_kg,selling_price_per_kg FROM products WHERE name != ? AND stock_kg > 0 ORDER BY name",(WHOLE,))
    if products.empty:
        st.warning("No sellable stock available. First add a purchase and record cutting & cleaning.")
    else:
        with st.form("bill_form"):
            customer = st.text_input("Customer name (optional)")
            phone = st.text_input("Mobile number (optional)")
            payment = st.selectbox("Payment method",["Cash","UPI","Card","Credit"])
            st.markdown("**Bill items** — enter quantity in KG (e.g. 500 grams = 0.5 KG).")
            lines=[]
            for _,p in products.iterrows():
                a,b,c=st.columns([3,1,1])
                with a: st.write(f"**{p['name']}**  · Available {p['stock_kg']:.3f} KG")
                with b: qty=st.number_input("Qty KG",min_value=0.0,max_value=float(p['stock_kg']),value=0.0,step=0.1,key="q_"+p['name'])
                with c: rate=st.number_input("Rate ₹/KG",min_value=0.0,value=float(p['selling_price_per_kg']),step=5.0,key="r_"+p['name'])
                if qty>0: lines.append((p['name'],qty,rate,qty*rate,float(p['stock_kg'])))
            discount=st.number_input("Discount (₹)",min_value=0.0,value=0.0,step=5.0)
            subtotal=sum(x[3] for x in lines)
            st.metric("Bill total",money(max(0,subtotal-discount)))
            submitted=st.form_submit_button("Save bill & update stock",type="primary")
        if submitted:
            if not lines:
                st.error("Add at least one item.")
            elif discount > subtotal:
                st.error("Discount cannot be greater than subtotal.")
            elif any(qty > avail+1e-9 for _,qty,_,_,avail in lines):
                st.error("One or more quantities exceed available stock.")
            else:
                total=subtotal-discount
                now=datetime.now()
                with db() as con:
                    invoice_no="SCS-"+now.strftime("%Y%m%d-%H%M%S-%f")[-18:]
                    cur=con.execute("""INSERT INTO invoices(invoice_no,bill_date,customer,phone,payment_method,subtotal,discount,total)
                                       VALUES(?,?,?,?,?,?,?,?)""",
                                    (invoice_no,now.isoformat(timespec="seconds"),customer,phone,payment,subtotal,discount,total))
                    iid=cur.lastrowid
                    for name,qty,rate,amount,_ in lines:
                        con.execute("INSERT INTO invoice_items(invoice_id,product,qty_kg,rate,amount) VALUES(?,?,?,?,?)",
                                    (iid,name,qty,rate,amount))
                        con.execute("UPDATE products SET stock_kg=stock_kg-?,selling_price_per_kg=? WHERE name=?",
                                    (qty,rate,name))
                st.success(f"Bill saved successfully! Invoice: {invoice_no} | Total: {money(total)}")
                st.info("Find the invoice in Reports → Invoice history. You can download the invoice data as CSV there.")

elif page == "Inventory & Prices":
    st.subheader("📊 Inventory and selling prices")
    df=read_df("SELECT id,name,stock_kg,avg_cost_per_kg,selling_price_per_kg FROM products ORDER BY name")
    for _,r in df.iterrows():
        with st.expander(r["name"]):
            st.write(f"Current stock: **{r['stock_kg']:.3f} KG** · Estimated average cost: **{money(r['avg_cost_per_kg'])}/KG**")
            if r["name"] != WHOLE:
                with st.form(f"price_{r['id']}"):
                    price=st.number_input("Selling price per KG (₹)",min_value=0.0,value=float(r["selling_price_per_kg"]),step=5.0)
                    save=st.form_submit_button("Update selling price")
                if save:
                    with db() as con: con.execute("UPDATE products SET selling_price_per_kg=? WHERE id=?",(price,int(r["id"])))
                    st.success("Price updated. Refresh the page to see the latest value.")
    st.dataframe(read_df("SELECT name AS Product,ROUND(stock_kg,3) AS 'Stock KG',ROUND(avg_cost_per_kg,2) AS 'Avg cost/KG',ROUND(selling_price_per_kg,2) AS 'Selling price/KG' FROM products"),
                 use_container_width=True,hide_index=True)
    st.caption("Stock corrections should be recorded through purchase, cutting/cleaning, and billing so the audit trail stays accurate.")

elif page == "Expenses":
    st.subheader("💸 Shop expenses")
    with st.form("expense_form"):
        d=st.date_input("Expense date",date.today())
        category=st.selectbox("Category",["Shop rent","Electricity","Transport","Packaging","Labour","Cleaning","Other"])
        note=st.text_input("Description")
        amount=st.number_input("Amount (₹)",min_value=0.0,value=0.0,step=10.0)
        save=st.form_submit_button("Save expense",type="primary")
    if save:
        if amount<=0: st.error("Enter an amount greater than zero.")
        else:
            with db() as con: con.execute("INSERT INTO expenses(expense_date,category,note,amount) VALUES(?,?,?,?)",(d.isoformat(),category,note,amount))
            st.success("Expense saved.")
    st.dataframe(read_df("SELECT expense_date AS Date,category AS Category,note AS Description,amount AS Amount FROM expenses ORDER BY id DESC LIMIT 100"),
                 use_container_width=True,hide_index=True)

elif page == "Reports":
    st.subheader("📈 Reports")
    start=st.date_input("From date",date.today().replace(day=1),key="report_start")
    end=st.date_input("To date",date.today(),key="report_end")
    if start>end:
        st.error("Start date must be on or before end date.")
    else:
        a,b,c=st.columns(3)
        sales=read_df("SELECT COALESCE(SUM(total),0) v FROM invoices WHERE date(bill_date) BETWEEN ? AND ?",(start.isoformat(),end.isoformat())).iloc[0,0]
        exp=read_df("SELECT COALESCE(SUM(amount),0) v FROM expenses WHERE expense_date BETWEEN ? AND ?",(start.isoformat(),end.isoformat())).iloc[0,0]
        purchased=read_df("SELECT COALESCE(SUM(total_cost),0) v FROM purchases WHERE purchase_date BETWEEN ? AND ?",(start.isoformat(),end.isoformat())).iloc[0,0]
        a.metric("Sales",money(sales)); b.metric("Expenses",money(exp)); c.metric("Chicken purchases",money(purchased))
        st.caption("Sales minus expenses is not net profit: stock cost, cutting loss, and unsold inventory also matter. Use the stock costing and sales records for a fuller accounting review.")
    st.markdown("### Invoice history")
    inv=read_df("""SELECT invoice_no AS Invoice, bill_date AS Date, customer AS Customer,
                   payment_method AS Payment, subtotal AS Subtotal, discount AS Discount, total AS Total
                   FROM invoices ORDER BY id DESC""")
    st.dataframe(inv,use_container_width=True,hide_index=True)
    if not inv.empty:
        st.download_button("Download invoice history CSV",inv.to_csv(index=False).encode("utf-8"),"sahil_chicken_invoices.csv","text/csv")
    st.markdown("### Sales item details")
    items=read_df("""SELECT i.invoice_no AS Invoice,i.bill_date AS Date,i.customer AS Customer,
                     ii.product AS Product,ii.qty_kg AS 'Quantity KG',ii.rate AS 'Rate/KG',ii.amount AS Amount
                     FROM invoice_items ii JOIN invoices i ON i.id=ii.invoice_id ORDER BY i.id DESC""")
    st.dataframe(items,use_container_width=True,hide_index=True)
    if not items.empty:
        st.download_button("Download sales items CSV",items.to_csv(index=False).encode("utf-8"),"sahil_chicken_sales_items.csv","text/csv")
    st.markdown("### Cutting & cleaning history")
    proc=read_df("SELECT process_date AS Date,input_kg AS 'Input KG',output_kg AS 'Sellable KG',loss_kg AS 'Reduction KG',loss_percent AS 'Reduction %',input_cost AS 'Input cost' FROM processing ORDER BY id DESC")
    st.dataframe(proc,use_container_width=True,hide_index=True)
    if not proc.empty:
        st.download_button("Download cutting history CSV",proc.to_csv(index=False).encode("utf-8"),"sahil_chicken_cutting.csv","text/csv")

st.divider()
st.caption("SAHIL CHICKEN SHOP · Local database · Keep regular backups of sahil_chicken_shop.db")
