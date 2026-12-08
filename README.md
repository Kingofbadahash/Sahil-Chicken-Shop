
# SAHIL CHICKEN SHOP

A starter billing and stock-management app for a chicken shop that buys whole chicken, records cleaning/cutting yield, and sells meat and by-products by KG.

## Run on a laptop / computer

1. Install Python 3.10 or newer.
2. Extract this ZIP folder.
3. Open Terminal / Command Prompt inside the extracted folder.
4. Run:

   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```

5. The app opens in your browser, usually at `http://localhost:8501`.

## Use on Android

The easiest way is to run the app on a computer and open its Streamlit network address from your phone while both devices are on the same Wi-Fi. For use from anywhere, deploy it to a hosting service and use a secure login / persistent database. Do not expose an unprotected shop app publicly.

## Daily workflow

1. **Purchase Stock:** enter supplier, whole-chicken KG, and purchase rate.
2. **Cutting & Cleaning:** enter input KG and the usable output KG for meat, boneless, liver, feet, skin, and other by-products. The app calculates reduction.
3. **Inventory & Prices:** set selling price per KG for each sellable product.
4. **New Bill:** enter customer details, quantities in KG (500 g = 0.5 KG), and payment method. Stock reduces automatically.
5. **Expenses / Reports:** record shop expenses and download CSV reports.

## Important notes

- Data is stored locally in `sahil_chicken_shop.db` in the app folder. Back up this file regularly.
- Cutting cost is spread across total sellable output as a blended average cost per KG. This is a practical estimate; different by-products may have different market values.
- This starter version does not yet create a formatted PDF invoice or handle GST. It saves bills and provides invoice/sales CSV reports.
- This is a starter application. Test it with sample records before using it for real business transactions.
