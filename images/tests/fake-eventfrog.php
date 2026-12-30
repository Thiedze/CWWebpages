<?php
// Fake Eventfrog API: answers with /testdata/fake.json; the file /testdata/offline simulates an outage.
if (is_file('/testdata/offline')) { http_response_code(503); exit; }
$orders = json_decode(file_get_contents('/testdata/fake.json'), true);
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
header('Content-Type: application/json');
if (str_ends_with($path, '/ticketcategories')) { echo '{"data":[{"id":1,"localizedInfos":[{"title":"Illumigon"}]}]}'; exit; }
if (str_ends_with($path, '/tickettransactions')) { echo json_encode(['data' => array_slice($orders, 100 * (($_GET['page'] ?? 1) - 1), 100)]); exit; }
foreach ($orders as $o) { if (str_ends_with($path, '/' . $o['id'])) { echo json_encode($o); exit; } }
http_response_code(404);
