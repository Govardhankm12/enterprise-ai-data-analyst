from app.safety.pii import mask_pii


row = {
    "id": 1,
    "name": "Arun Kumar",
    "email": "arun@company.com",
    "salary": 85000
}


masked_row = mask_pii(row)

print("Original:")
print(row)

print("\nMasked:")
print(masked_row)