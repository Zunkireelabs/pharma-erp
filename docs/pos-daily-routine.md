# POS daily routine (for counter staff)

The counter has **one POS session per day**. You open it in the morning and close it at night. ERPNext refuses to sell on a session that was opened on an earlier day.

## ADDING A NEW COUNTER PERSON (do this first, or their opening box is empty)
1. Create the user (Setup > User) and give the role **Sales User**. **Decision of the owner (2026-12-03): any Sales User opens and closes the counter** (we gave Sales User create/submit on POS Opening Entry and POS Closing Entry; ERPNext itself allows only Sales Manager and System Manager). Owner, please note: this lets every counter person close the drawer and count the cash.
2. Open **Selling > POS Profile > the counter (for now TEST-Counter-1)** and add the person in the **Applicable for Users** table. If they are not in this list, the **Create POS Opening Entry** box shows an EMPTY POS Profile list and they cannot start.
3. Only **one** session can be open per POS profile at a time. If someone else's session is open ("POS Opening Entry Exists"), they must close it first (Selling > POS Closing Entry).
4. Check: run the report **Counter staff not on the POS Profile** (Selling reports): it lists every enabled Sales User who is not on the list, and says whether that person may open a session.

## Morning: open the counter
1. Log in. You land on the **Point of Sale** screen.
2. A box called **Create POS Opening Entry** appears. Pick the company and the POS profile (the counter), check the **Cash** line (put the cash that is in the drawer, or 0), and press **Submit**.
3. The POS screen opens. You can sell.

## During the day
- Pick the medicine, press **Checkout**, check the payment (**Cash** is already filled in), then press **Complete Order**. Say Yes to "Permanently Submit".
- Cash customer: leave the customer as **Walk-in**. Walk-in must pay the full amount.
- Credit customer: pick or create a customer **with a phone number**, then take the payment as 0 (or part of it) and press **Complete Order**.
- To print: open the invoice and press **Print**. The bill is "Zunkiree Bill".

## Night: close the counter
1. In the **Selling** menu on the left, open **POS Closing Entry**, then press **New**.
2. Pick the POS Opening Entry of today (the open one). The sales of the day are filled in.
3. Count the cash in the drawer, type it in the **Closing Amount** of the Cash line, and press **Submit**.

## If the screen says "Outdated POS Opening Entry"
This means the counter was opened on an earlier day and not closed. Sales are refused until you fix it:
1. Close the old session: **Selling > POS Closing Entry > New**, pick the old POS Opening Entry, **Submit**.
2. Open a new one: go back to the **Point of Sale** screen (press the browser's refresh), fill the **Create POS Opening Entry** box, **Submit**.
3. Sell as usual.

ERPNext's own wording of this message cannot be changed without writing code (English translations are not applied), so this page is the plain version.

## Good to know
- Only one session can be open for the counter at a time. If two are open, ERPNext says "Multiple POS Opening Entry": close the extra one.
- A sale made before you opened the counter is refused: "POS Opening Entry Missing". Open the counter first.
- After a close, anyone still on the POS screen is told "POS has been closed". Refresh the page.
