import httpx

response = httpx.get(
    "https://httpbin.org/get",
    timeout=10.0,
)

print("Status code:", response.status_code)

print("Response JSON:")
print(response.json())
