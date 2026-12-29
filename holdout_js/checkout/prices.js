// Prices are in paise, so there are no decimals to round
const PRICES = { tea: 1250, cake: 4000 };

function priceOf(item) {
  return PRICES[item];
}

module.exports = { priceOf };
