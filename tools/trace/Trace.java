import com.mojang.authlib.GameProfile;
import io.netty.channel.embedded.EmbeddedChannel;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.Connection;
import net.minecraft.network.protocol.PacketFlow;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.CommonListenerCookie;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.gamerules.GameRules;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Plays scenarios on the official server and writes down every block that changes, tick by tick, as
 * what pkg/blocks must do too. See run.sh, and pkg/blocks/traces/README.md for the format.
 */
public final class Trace {
    /** Scenarios stand this far apart, so that they cannot touch. */
    private static final int SPACING = 64;
    private static final int HEIGHT = 100;

    public static void main(String[] args) throws Exception {
        Path in = Path.of(args[0]);
        Path out = Path.of(args[1]);
        net.minecraft.server.Main.main(new String[] {"nogui"});
        MinecraftServer server = findServer();
        while (!server.isReady()) {
            Thread.sleep(50);
        }
        List<Scenario> scenarios = new ArrayList<>();
        try (var files = Files.list(in)) {
            for (Path file : files.filter(f -> f.toString().endsWith(".txt")).sorted().toList()) {
                scenarios.addAll(Scenario.read(file, scenarios.size()));
            }
        }
        server.execute(() -> new Runner(server, scenarios, out).start());
    }

    /** The server keeps itself to itself, but its thread runs a method of it. */
    private static MinecraftServer findServer() throws Exception {
        while (true) {
            for (Thread thread : Thread.getAllStackTraces().keySet()) {
                if (!thread.getName().equals("Server thread")) {
                    continue;
                }
                var holder = Thread.class.getDeclaredField("holder");
                holder.setAccessible(true);
                Object fields = holder.get(thread);
                var task = fields.getClass().getDeclaredField("task");
                task.setAccessible(true);
                Object runnable = task.get(fields);
                for (var field : runnable.getClass().getDeclaredFields()) {
                    field.setAccessible(true);
                    if (field.get(runnable) instanceof java.util.concurrent.atomic.AtomicReference<?> reference
                            && reference.get() instanceof MinecraftServer server) {
                        return server;
                    }
                }
            }
            Thread.sleep(50);
        }
    }

    private static final class Scenario {
        final String file;
        final String name;
        final BlockPos origin;
        final List<String> steps = new ArrayList<>();
        final StringBuilder out = new StringBuilder();
        final Map<BlockPos, BlockState> seen = new TreeMap<>();
        BlockPos size = new BlockPos(16, 8, 16);
        int next;
        int waiting;
        int tick;

        Scenario(String file, String name, int index) {
            this.file = file;
            this.name = name;
            this.origin = new BlockPos(index * SPACING, HEIGHT, 0);
        }

        static List<Scenario> read(Path file, int first) throws IOException {
            List<Scenario> found = new ArrayList<>();
            for (String line : Files.readAllLines(file)) {
                line = line.strip();
                if (line.isEmpty() || line.startsWith("#")) {
                    continue;
                }
                if (line.startsWith("scenario ")) {
                    String name = line.substring(9);
                    found.add(new Scenario(file.getFileName().toString(), name, first + found.size()));
                } else {
                    found.getLast().steps.add(line);
                }
            }
            return found;
        }

        boolean done() {
            return next == steps.size() && waiting == 0;
        }
    }

    private static final class Runner {
        private final MinecraftServer server;
        private final ServerLevel level;
        private final List<Scenario> scenarios;
        private final Path out;
        private ServerPlayer player;
        private boolean finished;

        Runner(MinecraftServer server, List<Scenario> scenarios, Path out) {
            this.server = server;
            this.level = server.overworld();
            this.scenarios = scenarios;
            this.out = out;
        }

        void start() {
            GameRules rules = level.getGameRules();
            rules.set(GameRules.RANDOM_TICK_SPEED, 0, server);
            rules.set(GameRules.SPAWN_MOBS, false, server);
            // Items would press plates and tripwire.
            rules.set(GameRules.BLOCK_DROPS, false, server);
            for (Scenario scenario : scenarios) {
                for (int x = -1; x <= 2; x++) {
                    for (int z = -1; z <= 2; z++) {
                        level.setChunkForced((scenario.origin.getX() >> 4) + x, z, true);
                    }
                }
            }
            player = makePlayer();
            // Tickets need a tick before their chunks tick.
            int[] warmup = {40};
            server.addTickable(() -> {
                if (finished) {
                    return;
                }
                try {
                    if (warmup[0]-- > 0) {
                        return;
                    }
                    server.tickRateManager().requestGameToSprint(1_000_000);
                    step();
                } catch (Throwable error) {
                    error.printStackTrace();
                    Runtime.getRuntime().halt(1);
                }
            });
        }

        private ServerPlayer makePlayer() {
            GameProfile profile = new GameProfile(new UUID(0, 1), "tracer");
            CommonListenerCookie cookie = CommonListenerCookie.createInitial(profile, false);
            ServerPlayer made = new ServerPlayer(server, level, profile, cookie.clientInformation());
            Connection connection = new Connection(PacketFlow.SERVERBOUND);
            new EmbeddedChannel(connection);
            server.getPlayerList().placeNewPlayer(connection, made, cookie);
            made.setGameMode(GameType.CREATIVE);
            made.setNoGravity(true);
            return made;
        }

        /** Runs after every tick of the world. */
        private void step() throws Exception {
            boolean busy = false;
            for (Scenario scenario : scenarios) {
                if (scenario.waiting > 0) {
                    scenario.waiting--;
                    scenario.tick++;
                    record(scenario, "@" + scenario.tick);
                }
                while (scenario.waiting == 0 && scenario.next < scenario.steps.size()) {
                    String line = scenario.steps.get(scenario.next++);
                    act(scenario, line);
                }
                busy |= !scenario.done();
            }
            if (busy) {
                return;
            }
            finished = true;
            Map<String, StringBuilder> files = new TreeMap<>();
            for (Scenario scenario : scenarios) {
                files.computeIfAbsent(scenario.file, f -> new StringBuilder())
                    .append("scenario ").append(scenario.name).append('\n')
                    .append("origin ").append(show(scenario.origin)).append('\n')
                    .append(scenario.out);
            }
            Files.createDirectories(out);
            for (var file : files.entrySet()) {
                Files.writeString(out.resolve(file.getKey()), file.getValue());
            }
            // Nothing in this world is worth saving.
            Runtime.getRuntime().halt(0);
        }

        private void act(Scenario scenario, String line) throws Exception {
            String[] words = line.split(" +");
            if (words[0].equals("size")) {
                scenario.size = new BlockPos(number(words[1]), number(words[2]), number(words[3]));
                scenario.out.append(line).append('\n');
                return;
            }
            scenario.out.append(line).append('\n');
            if (words[0].equals("tick")) {
                scenario.waiting = number(words[1]);
                return;
            }
            BlockPos pos = scenario.origin.offset(number(words[1]), number(words[2]), number(words[3]));
            switch (words[0]) {
                // Without any reaction, to lay things out.
                case "put" -> {
                    level.setBlock(pos, parse(words[4]), 2 | 16 | 512);
                    scenario.seen.put(pos.subtract(scenario.origin), level.getBlockState(pos));
                    return;
                }
                case "set" -> level.setBlock(pos, parse(words[4]), 3);
                case "break" -> player.gameMode.destroyBlock(pos);
                case "use" -> use(words, pos);
                default -> throw new IllegalArgumentException(line);
            }
            record(scenario, "=");
        }

        /** use X Y Z FACE ITEM CURSOR_X CURSOR_Y CURSOR_Z YAW PITCH [sneak] */
        private void use(String[] words, BlockPos pos) {
            Direction face = Direction.byName(words[4]);
            ItemStack stack = words[5].equals("-")
                ? ItemStack.EMPTY
                : new ItemStack(BuiltInRegistries.ITEM.getValue(Identifier.parse(words[5])), 64);
            Vec3 cursor = new Vec3(
                Double.parseDouble(words[6]), Double.parseDouble(words[7]), Double.parseDouble(words[8]));
            float yaw = Float.parseFloat(words[9]);
            float pitch = Float.parseFloat(words[10]);
            // Out of the way of what is placed.
            player.snapTo(pos.getX() + 0.5, pos.getY() + 20, pos.getZ() + 0.5, yaw, pitch);
            player.setYHeadRot(yaw);
            player.setShiftKeyDown(words.length > 11 && words[11].equals("sneak"));
            player.setItemInHand(InteractionHand.MAIN_HAND, stack);
            var hit = new BlockHitResult(Vec3.atLowerCornerOf(pos).add(cursor), face, pos, false);
            player.gameMode.useItemOn(player, level, stack, InteractionHand.MAIN_HAND, hit);
            player.setShiftKeyDown(false);
        }

        private void record(Scenario scenario, String label) {
            StringBuilder changes = new StringBuilder();
            for (BlockPos at : BlockPos.betweenClosed(BlockPos.ZERO, scenario.size.offset(-1, -1, -1))) {
                BlockState state = level.getBlockState(scenario.origin.offset(at));
                BlockState old = scenario.seen.get(at);
                if (old == state || old == null && state.isAir()) {
                    continue;
                }
                BlockPos key = at.immutable();
                scenario.seen.put(key, state);
                changes.append(label).append(' ').append(show(key)).append(' ')
                    .append(BlockStateParser.serialize(state).replace("minecraft:", "")).append('\n');
            }
            scenario.out.append(changes);
        }

        private static BlockState parse(String text) throws Exception {
            return BlockStateParser.parseForBlock(BuiltInRegistries.BLOCK, text, false).blockState();
        }

        private static int number(String word) {
            return Integer.parseInt(word);
        }

        private static String show(BlockPos pos) {
            return pos.getX() + " " + pos.getY() + " " + pos.getZ();
        }
    }
}
