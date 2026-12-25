export const productQualityOptions = [
  { value: 'premium', label: 'Premium Quality – Tayo Aad u Sarreysa' },
  { value: 'high', label: 'High Quality – Tayo Sare' },
  { value: 'standard', label: 'Standard Quality – Tayo Dhexdhexaad ah' },
  { value: 'low', label: 'Low Quality – Tayo Hoose' },
  { value: 'poor', label: 'Poor Quality – Tayo Aad u Hoose' },
]

export const productQualityLabels = Object.fromEntries(
  productQualityOptions.map(({ value, label }) => [value, label]),
)
