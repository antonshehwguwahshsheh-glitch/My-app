import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:image_picker/image_picker.dart';
import 'dart:convert';

void main() => runApp(const MyApp());

class MyApp extends StatelessWidget {
  const MyApp({super.key});
  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Макс',
      theme: ThemeData.dark(),
      home: const LoginScreen(),
    );
  }
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  _LoginScreenState createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final userCtrl = TextEditingController();
  final passCtrl = TextEditingController();
  String status = "";
  // ВАЖНО: ТУТ ТВОЙ IP С WISPBYPE
  final String serverIp = '78.154.103.52:12370'; 

  Future<void> login() async {
    setState(() => status = "Загрузка...");
    try {
      final res = await http.post(
        Uri.parse('http://$serverIp/login'),
        headers: {"Content-Type": "application/json"},
        body: jsonEncode({"username": userCtrl.text, "password": passCtrl.text}),
      );
      final data = jsonDecode(res.body);
      if (data.containsKey('token')) {
        Navigator.push(context, MaterialPageRoute(
          builder: (_) => ChatScreen(token: data['token'], ip: serverIp, username: data['username'], avatar: data['avatar'])
        ));
      } else { setState(() => status = "Ошибка входа"); }
    } catch (e) { setState(() => status = "Ошибка сети"); }
  }

  Future<void> register() async {
    setState(() => status = "Регистрация...");
    try {
      final res = await http.post(
        Uri.parse('http://$serverIp/register'),
        headers: {"Content-Type": "application/json"},
        body: jsonEncode({"username": userCtrl.text, "password": passCtrl.text}),
      );
      final data = jsonDecode(res.body);
      if (data.containsKey('ok')) { setState(() => status = "Успешно! Войдите."); }
      else { setState(() => status = data['error']); }
    } catch (e) { setState(() => status = "Ошибка сети"); }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text("Вход в Макс")),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            TextField(controller: userCtrl, decoration: const InputDecoration(labelText: "Логин")),
            TextField(controller: passCtrl, decoration: const InputDecoration(labelText: "Пароль"), obscureText: true),
            const SizedBox(height: 20),
            ElevatedButton(onPressed: login, child: const Text("Войти")),
            TextButton(onPressed: register, child: const Text("Создать аккаунт")),
            const SizedBox(height: 20),
            Text(status, style: const TextStyle(color: Colors.red)),
          ],
        ),
      ),
    );
  }
}

class ChatScreen extends StatefulWidget {
  final String token, ip, username, avatar;
  const ChatScreen({super.key, required this.token, required this.ip, required this.username, required this.avatar});
  @override
  _ChatScreenState createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  late WebSocketChannel channel;
  final msgCtrl = TextEditingController();
  List<Map<String, dynamic>> messages = [];
  String myAvatar = "";

  @override
  void initState() {
    super.initState();
    myAvatar = widget.avatar;
    channel = WebSocketChannel.connect(Uri.parse('ws://${widget.ip}/ws?token=${widget.token}'));
    channel.stream.listen((msg) {
      final data = jsonDecode(msg);
      setState(() { messages.add({"user": data['user'], "text": data['text'], "type": data.get('type', 'text')}); });
    });
  }

  Future<void> pickAvatar() async {
    final picker = ImagePicker();
    final pickedFile = await picker.pickImage(source: ImageSource.gallery);
    if (pickedFile == null) return;
    var request = http.MultipartRequest('POST', Uri.parse('http://${widget.ip}/upload_avatar'));
    request.fields['token'] = widget.token;
    request.files.add(await http.MultipartFile.fromPath('file', pickedFile.path));
    var response = await request.send();
    if (response.statusCode == 200) {
      setState(() => myAvatar = "/avatars/${widget.username}.jpg");
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text("Аватар обновлен!")));
    }
  }

  void sendMessage({String type = "text"}) {
    if (type == "call") { channel.sink.add(jsonEncode({"text": "Входящий звонок...", "type": "call"})); }
    else if (msgCtrl.text.isNotEmpty) { channel.sink.add(jsonEncode({"text": msgCtrl.text, "type": "text"})); msgCtrl.clear(); }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text("Макс Чат"),
        actions: [
          IconButton(icon: const Icon(Icons.phone, color: Colors.green), onPressed: () => sendMessage(type: "call")),
          IconButton(icon: const Icon(Icons.image), onPressed: pickAvatar),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView.builder(
              itemCount: messages.length,
              itemBuilder: (_, i) {
                final msg = messages[i];
                bool isCall = msg['type'] == 'call';
                return ListTile(
                  leading: CircleAvatar(
                    backgroundImage: NetworkImage("http://${widget.ip}/avatars/${msg['user']}.jpg"),
                    child: const Icon(Icons.person),
                  ),
                  title: Text(msg['user'], style: const TextStyle(fontWeight: FontWeight.bold)),
                  subtitle: Text(isCall ? "📞 ${msg['text']}" : msg['text'], style: TextStyle(color: isCall ? Colors.green : Colors.white)),
                );
              },
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(10),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: msgCtrl,
                    decoration: const InputDecoration(hintText: "Сообщение..."),
                    onSubmitted: (_) => sendMessage(),
                  ),
                ),
                IconButton(icon: const Icon(Icons.send, color: Colors.blue), onPressed: () => sendMessage()),
              ],
            ),
          )
        ],
      ),
    );
  }
}
