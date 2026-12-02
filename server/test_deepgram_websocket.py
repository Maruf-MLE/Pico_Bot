"""
Test Deepgram WebSocket connection directly.
Debug step-by-step to find the issue.
"""

import asyncio
import os
import sys
from pathlib import Path

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv()

async def test_deepgram_websocket():
    """Test Deepgram WebSocket step by step."""
    
    print("=" * 80)
    print("🔍 DEEPGRAM WEBSOCKET DEBUG TEST")
    print("=" * 80)
    
    # Step 1: Check environment
    api_key = os.getenv("DEEPGRAM_API_KEY")
    print(f"\n✅ Step 1: Environment Check")
    print(f"   DEEPGRAM_API_KEY: {api_key[:10]}... (length: {len(api_key) if api_key else 0})")
    
    if not api_key:
        print("   ❌ ERROR: No API key found!")
        return
    
    # Step 2: Import Deepgram
    print(f"\n✅ Step 2: Import Deepgram SDK")
    try:
        from deepgram import AsyncDeepgramClient
        from deepgram.core.events import EventType
        print(f"   ✅ AsyncDeepgramClient imported")
        print(f"   ✅ EventType imported: {[e for e in dir(EventType) if not e.startswith('_')]}")
    except ImportError as e:
        print(f"   ❌ Import error: {e}")
        return
    
    # Step 3: Create client
    print(f"\n✅ Step 3: Create AsyncDeepgramClient")
    try:
        client = AsyncDeepgramClient(api_key=api_key)
        print(f"   ✅ Client created successfully")
    except Exception as e:
        print(f"   ❌ Client creation failed: {e}")
        return
    
    # Step 4: Create dummy audio (silence - 16kHz, mono, 16-bit)
    print(f"\n✅ Step 4: Generate test audio")
    sample_rate = 16000
    duration_seconds = 2
    # Create 2 seconds of silence (16-bit PCM)
    audio_bytes = b'\x00\x00' * (sample_rate * duration_seconds)
    print(f"   ✅ Generated {len(audio_bytes)} bytes of test audio ({duration_seconds}s)")
    
    # Step 5: Connect to WebSocket
    print(f"\n✅ Step 5: Connect to Deepgram WebSocket")
    
    messages_received = []
    connection_opened = False
    connection_closed = False
    error_received = None
    
    try:
        async with client.listen.v1.connect(
            model="nova-3",
            language="en",
            smart_format=True,
            encoding="linear16",
            sample_rate=16000,
        ) as connection:
            
            print(f"   ✅ WebSocket context entered")
            
            # Define handlers
            async def on_open(event):
                nonlocal connection_opened
                connection_opened = True
                print(f"\n   🟢 EVENT: Connection OPENED")
                print(f"      Event type: {type(event)}")
            
            async def on_message(result):
                messages_received.append(result)
                print(f"\n   📨 EVENT: Message received #{len(messages_received)}")
                print(f"      Type: {type(result).__name__}")
                
                # Try to extract transcript
                if hasattr(result, 'channel'):
                    print(f"      Has channel: Yes")
                    if result.channel and hasattr(result.channel, 'alternatives'):
                        print(f"      Has alternatives: Yes")
                        if result.channel.alternatives:
                            transcript = result.channel.alternatives[0].transcript
                            print(f"      Transcript: '{transcript}'")
                else:
                    print(f"      No channel in message")
                    print(f"      Attributes: {dir(result)[:10]}")
            
            async def on_error(error):
                nonlocal error_received
                error_received = error
                print(f"\n   ❌ EVENT: Error received")
                print(f"      Error: {error}")
            
            async def on_close(event):
                nonlocal connection_closed
                connection_closed = True
                print(f"\n   🔴 EVENT: Connection CLOSED")
                print(f"      Total messages: {len(messages_received)}")
            
            # Register handlers
            connection.on(EventType.OPEN, on_open)
            connection.on(EventType.MESSAGE, on_message)
            connection.on(EventType.ERROR, on_error)
            connection.on(EventType.CLOSE, on_close)
            
            print(f"   ✅ Event handlers registered")
            
            # Start listening
            print(f"\n✅ Step 6: Start listening")
            
            # Create audio sender task
            async def send_audio_task():
                chunk_size = 8192
                chunks_sent = 0
                print(f"\n✅ Step 7: Send audio data (concurrent)")
                
                for i in range(0, len(audio_bytes), chunk_size):
                    chunk = audio_bytes[i:i + chunk_size]
                    await connection.send_media(chunk)
                    chunks_sent += 1
                    if chunks_sent <= 3:
                        print(f"   Sent chunk #{chunks_sent}: {len(chunk)} bytes")
                
                print(f"   ✅ Total chunks sent: {chunks_sent}")
            
            # Start listening and send audio CONCURRENTLY
            await asyncio.gather(
                connection.start_listening(),
                send_audio_task()
            )
            
            print(f"   ✅ start_listening() and audio send complete")
            print(f"   Connection opened: {connection_opened}")
            
            # Wait for response
            print(f"\n✅ Step 8: Wait for response")
            for i in range(5):
                await asyncio.sleep(1)
                print(f"   Waiting... {i+1}s (messages: {len(messages_received)})")
                
                if len(messages_received) > 0:
                    break
    
    except Exception as e:
        print(f"\n   ❌ EXCEPTION in WebSocket: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Final status
    print(f"\n" + "=" * 80)
    print(f"📊 TEST RESULTS:")
    print(f"   Connection opened: {connection_opened}")
    print(f"   Connection closed: {connection_closed}")
    print(f"   Messages received: {len(messages_received)}")
    print(f"   Error received: {error_received}")
    print("=" * 80)
    
    if messages_received:
        print(f"✅ SUCCESS: Received {len(messages_received)} messages")
    else:
        print(f"❌ FAILED: No messages received")

if __name__ == "__main__":
    asyncio.run(test_deepgram_websocket())
