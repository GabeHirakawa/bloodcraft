import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.TreeMap;
import it.unimi.dsi.fastutil.objects.Object2IntMap;
import net.minecraft.SharedConstants;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.LayeredRegistryAccess;
import net.minecraft.core.Registry;
import net.minecraft.core.RegistrySynchronization;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.nbt.ListTag;
import net.minecraft.nbt.NbtIo;
import net.minecraft.nbt.NbtOps;
import net.minecraft.nbt.Tag;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.Bootstrap;
import net.minecraft.server.RegistryLayer;
import net.minecraft.server.WorldLoader;
import net.minecraft.server.packs.repository.ServerPacksSource;
import net.minecraft.server.permissions.PermissionSet;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.tags.TagNetworkSerialization;
import net.minecraft.world.attribute.EnvironmentAttributes;
import net.minecraft.world.effect.MobEffect;
import net.minecraft.world.entity.EntityAttachment;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.ai.attributes.Attribute;
import net.minecraft.world.entity.ai.attributes.DefaultAttributes;
import net.minecraft.world.entity.ai.attributes.RangedAttribute;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.StandingAndWallBlockItem;
import net.minecraft.world.item.alchemy.Potion;
import net.minecraft.world.level.EmptyBlockGetter;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.biome.Biome;
import net.minecraft.world.level.biome.MobSpawnSettings;
import net.minecraft.world.level.block.BasePressurePlateBlock;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.ButtonBlock;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.GrowingPlantBlock;
import net.minecraft.world.level.block.SupportType;
import net.minecraft.world.level.block.TrapDoorBlock;
import net.minecraft.world.level.block.WeatheringCopper;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockSetType;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.pathfinder.PathComputationType;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.phys.shapes.VoxelShape;

/**
 * Writes the facts about blocks, entities, registries and tags that Mojang's own data generator
 * leaves out, as JSON for apps/datagen. Runs against the official server's classes: see run.sh.
 */
public final class Extract {
    private static final Gson GSON = new Gson();
    private static final EmptyBlockGetter VOID = EmptyBlockGetter.INSTANCE;
    private static final BlockPos ORIGIN = BlockPos.ZERO;

    /** Every distinct shape once, as a list of boxes; states refer to them by index. */
    private final Map<List<List<Double>>, Integer> shapes = new LinkedHashMap<>();

    public static void main(String[] args) throws Exception {
        Path out = Path.of(args[0]);
        Files.createDirectories(out);
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        // Loading the vanilla pack also binds tags and item components to the static registries.
        LayeredRegistryAccess<RegistryLayer> registries = loadVanilla();
        Extract extract = new Extract();
        write(out, "version.json", version());
        write(out, "blocks.json", extract.blocks());
        write(out, "behaviors.json", behaviors());
        write(out, "items.json", items());
        write(out, "entities.json", entities());
        write(out, "registries.json", builtInRegistries());
        write(out, "synced_registries.json", syncedRegistries(registries));
        write(out, "tags.json", tags(registries));
        write(out, "spawns.json", spawns(registries));
        write(out, "effects.json", effects());
        write(out, "attributes.json", attributes());
        write(out, "potions.json", potions());
        System.exit(0); // The loader's worker threads are not daemons.
    }

    private static LayeredRegistryAccess<RegistryLayer> loadVanilla() {
        var packs = ServerPacksSource.createVanillaTrustedRepository();
        var config = new WorldLoader.PackConfig(packs, WorldDataConfiguration.DEFAULT, false, true);
        var init = new WorldLoader.InitConfig(
            config, Commands.CommandSelection.DEDICATED, PermissionSet.ALL_PERMISSIONS);
        return WorldLoader.<Object, LayeredRegistryAccess<RegistryLayer>>load(
            init,
            context -> new WorldLoader.DataLoadOutput<>(null, context.datapackDimensions()),
            (resources, server, access, cookie) -> {
                resources.close();
                return access;
            },
            Runnable::run,
            Runnable::run).join();
    }

    @SuppressWarnings("deprecation")
    private static JsonObject version() {
        var current = SharedConstants.getCurrentVersion();
        JsonObject o = new JsonObject();
        o.addProperty("name", current.name());
        o.addProperty("protocol", SharedConstants.getProtocolVersion());
        o.addProperty("data_version", SharedConstants.WORLD_VERSION);
        return o;
    }

    private JsonObject blocks() {
        Map<Block, String> blockEntities = new IdentityHashMap<>();
        for (var type : BuiltInRegistries.BLOCK_ENTITY_TYPE) {
            for (Block block : BuiltInRegistries.BLOCK) {
                if (type.isValid(block.defaultBlockState())) {
                    blockEntities.put(block, BuiltInRegistries.BLOCK_ENTITY_TYPE.getKey(type).toString());
                }
            }
        }
        JsonArray blocks = new JsonArray();
        for (Block block : BuiltInRegistries.BLOCK) {
            blocks.add(block(block, blockEntities.get(block)));
        }
        JsonObject o = new JsonObject();
        o.add("blocks", blocks);
        o.add("shapes", GSON.toJsonTree(shapes.keySet()));
        return o;
    }

    private JsonObject block(Block block, String blockEntity) {
        List<BlockState> states = block.getStateDefinition().getPossibleStates();
        int first = Block.getId(states.getFirst());
        JsonArray properties = new JsonArray();
        for (Property<?> property : block.getStateDefinition().getProperties()) {
            properties.add(property(property));
        }
        BlockState normal = block.defaultBlockState();
        JsonObject o = new JsonObject();
        o.addProperty("name", BuiltInRegistries.BLOCK.getKey(block).toString());
        o.addProperty("first_state", first);
        o.addProperty("default_state", Block.getId(normal));
        o.add("properties", properties);
        o.addProperty("item", BuiltInRegistries.ITEM.getKey(block.asItem()).toString());
        o.addProperty("block_entity", blockEntity);
        o.addProperty("hardness", block.defaultDestroyTime());
        o.addProperty("blast_resistance", block.getExplosionResistance());
        o.addProperty("friction", block.getFriction());
        o.addProperty("speed_factor", block.getSpeedFactor());
        o.addProperty("jump_factor", block.getJumpFactor());
        o.addProperty("loot_table", block.getLootTable().map(k -> k.identifier().toString()).orElse(null));
        o.addProperty("sounds", normal.getSounds().map(k -> k.identifier().toString()).orElse(null));
        JsonArray rows = new JsonArray();
        for (int i = 0; i < states.size(); i++) {
            BlockState state = states.get(i);
            if (Block.getId(state) != first + i) {
                throw new IllegalStateException("states of " + block + " are not consecutive");
            }
            checkNumbering(block, state, i);
            rows.add(state(state));
        }
        o.add("states", rows);
        return o;
    }

    /** gamedata computes ids from properties, counting with the last property fastest. */
    private static void checkNumbering(Block block, BlockState state, int index) {
        int rest = index;
        for (Property<?> property : List.copyOf(block.getStateDefinition().getProperties()).reversed()) {
            int size = property.getPossibleValues().size();
            if (property.getPossibleValues().indexOf(state.getValue(property)) != rest % size) {
                throw new IllegalStateException("unexpected state numbering in " + block);
            }
            rest /= size;
        }
    }

    private static <T extends Comparable<T>> JsonObject property(Property<T> property) {
        JsonArray values = new JsonArray();
        property.getPossibleValues().forEach(value -> values.add(property.getName(value)));
        JsonObject o = new JsonObject();
        o.addProperty("name", property.getName());
        o.add("values", values);
        return o;
    }

    @SuppressWarnings("deprecation") // Mojang still uses isSolid and liquid itself.
    private JsonObject state(BlockState state) {
        JsonArray flags = new JsonArray();
        flag(flags, "air", state.isAir());
        flag(flags, "solid", state.isSolid());
        flag(flags, "liquid", state.liquid());
        flag(flags, "replaceable", state.canBeReplaced());
        flag(flags, "random_ticks", state.isRandomlyTicking());
        flag(flags, "needs_tool", state.requiresCorrectToolForDrops());
        flag(flags, "lava_ignites", state.ignitedByLava());
        flag(flags, "conducts_redstone", state.isRedstoneConductor(VOID, ORIGIN));
        flag(flags, "signal_source", state.isSignalSource());
        flag(flags, "analog_output", state.hasAnalogOutputSignal());
        flag(flags, "full_cube", state.isCollisionShapeFullBlock(VOID, ORIGIN));
        flag(flags, "occludes", state.canOcclude());
        flag(flags, "shape_occludes_light", state.useShapeForLightOcclusion());
        flag(flags, "skylight_passes", state.propagatesSkylightDown());
        flag(flags, "suffocates", state.isSuffocating(VOID, ORIGIN));
        flag(flags, "motion_blocking", Heightmap.Types.MOTION_BLOCKING.isOpaque().test(state));
        flag(flags, "motion_blocking_no_leaves",
            Heightmap.Types.MOTION_BLOCKING_NO_LEAVES.isOpaque().test(state));
        flag(flags, "ocean_floor", Heightmap.Types.OCEAN_FLOOR.isOpaque().test(state));
        for (Direction side : Direction.values()) {
            flag(flags, "opaque_" + side.getSerializedName(),
                Block.isFaceFull(state.getFaceOcclusionShape(side), side));
        }
        for (Direction side : Direction.values()) {
            flag(flags, "sturdy_" + side.getSerializedName(), state.isFaceSturdy(VOID, ORIGIN, side));
        }
        flag(flags, "walk_through", state.isPathfindable(PathComputationType.LAND));
        flag(flags, "mobs_appear_on", state.isValidSpawn(VOID, ORIGIN, EntityTypes.ZOMBIE));
        var fluid = state.getFluidState();
        JsonObject o = new JsonObject();
        o.add("flags", flags);
        o.addProperty("light", state.getLightEmission());
        o.addProperty("opacity", state.getLightDampening());
        o.addProperty("piston", state.getPistonPushReaction().name().toLowerCase(Locale.ROOT));
        o.addProperty("fluid", BuiltInRegistries.FLUID.getKey(fluid.getType()).toString());
        o.addProperty("fluid_level", fluid.getAmount());
        o.addProperty("collision", shape(state.getCollisionShape(VOID, ORIGIN)));
        o.addProperty("outline", shape(state.getShape(VOID, ORIGIN)));
        o.addProperty("map_color", state.getMapColor(VOID, ORIGIN).id);
        return o;
    }

    /** How each block acts, for pkg/blocks: the class that defines it and what sets it apart there. */
    private static JsonArray behaviors() throws ReflectiveOperationException {
        Map<Block, Block> walls = new IdentityHashMap<>();
        for (Item item : BuiltInRegistries.ITEM) {
            if (item instanceof StandingAndWallBlockItem places) {
                walls.put(places.getBlock(), (Block) value(places, "wallBlock"));
            }
        }
        JsonArray blocks = new JsonArray();
        for (Block block : BuiltInRegistries.BLOCK) {
            JsonObject o = new JsonObject();
            o.addProperty("name", name(block));
            // Block itself has no rules, so an empty kind says that there is nothing special.
            o.addProperty("kind", block.getClass().getSimpleName().replaceAll("^Weathering|Block$", ""));
            JsonObject related = new JsonObject();
            for (Class<?> type = block.getClass(); type != Block.class; type = type.getSuperclass()) {
                for (Field field : type.getDeclaredFields()) {
                    if (!Modifier.isStatic(field.getModifiers())) {
                        field.setAccessible(true);
                        relate(related, field.getName(), field.get(block));
                    }
                }
            }
            if (walls.containsKey(block)) {
                related.addProperty("wall", name(walls.get(block)));
            }
            WeatheringCopper.getNext(block).ifPresent(next -> related.addProperty("weathered", name(next)));
            if (block instanceof GrowingPlantBlock) {
                related.addProperty("body", name((Block) call(GrowingPlantBlock.class, block, "getBodyBlock")));
                related.addProperty("head", name((Block) call(GrowingPlantBlock.class, block, "getHeadBlock")));
            }
            o.add("related", related);
            o.addProperty("ignite_odds", ((Object2IntMap<?>) value(Blocks.FIRE, "igniteOdds")).getInt(block));
            o.addProperty("burn_odds", ((Object2IntMap<?>) value(Blocks.FIRE, "burnOdds")).getInt(block));
            o.addProperty("press_ticks", block instanceof ButtonBlock ? (int) value(block, "ticksToStayPressed") : 0);
            BlockSetType set = block instanceof DoorBlock || block instanceof TrapDoorBlock
                || block instanceof BasePressurePlateBlock ? (BlockSetType) value(block, "type") : null;
            o.addProperty("opens_by_hand", set != null && set.canOpenByHand());
            o.addProperty("pressed_by_items",
                set != null && set.pressurePlateSensitivity() == BlockSetType.PressurePlateSensitivity.EVERYTHING);
            o.addProperty("instrument", block.defaultBlockState().instrument().getSerializedName());
            JsonArray supports = new JsonArray();
            for (BlockState state : block.getStateDefinition().getPossibleStates()) {
                supports.add(supports(state));
            }
            o.add("supports", supports);
            blocks.add(o);
        }
        return blocks;
    }

    private static void relate(JsonObject related, String field, Object value) {
        if (value instanceof Block block) {
            related.addProperty(field, name(block));
        } else if (value instanceof ResourceKey<?> key && key.registryKey().equals(Registries.BLOCK)) {
            related.addProperty(field, key.identifier().toString());
        }
    }

    /** Bits 0 to 5: the middle of each side carries weight. Bits 6 to 11: its rim does. */
    private static int supports(BlockState state) {
        int bits = 0;
        for (Direction side : Direction.values()) {
            if (state.isFaceSturdy(VOID, ORIGIN, side, SupportType.CENTER)) {
                bits |= 1 << side.ordinal();
            }
            if (state.isFaceSturdy(VOID, ORIGIN, side, SupportType.RIGID)) {
                bits |= 64 << side.ordinal();
            }
        }
        return bits;
    }

    private static String name(Block block) {
        return BuiltInRegistries.BLOCK.getKey(block).toString();
    }

    private static Object value(Object owner, String name) throws ReflectiveOperationException {
        for (Class<?> type = owner.getClass(); type != null; type = type.getSuperclass()) {
            for (Field field : type.getDeclaredFields()) {
                if (field.getName().equals(name)) {
                    field.setAccessible(true);
                    return field.get(owner);
                }
            }
        }
        throw new NoSuchFieldException(name);
    }

    private static Object call(Class<?> type, Object owner, String name) throws ReflectiveOperationException {
        var method = type.getDeclaredMethod(name);
        method.setAccessible(true);
        return method.invoke(owner);
    }

    private static void flag(JsonArray flags, String name, boolean set) {
        if (set) {
            flags.add(name);
        }
    }

    private int shape(VoxelShape shape) {
        List<List<Double>> boxes = new ArrayList<>();
        for (AABB b : shape.toAabbs()) {
            boxes.add(List.of(b.minX, b.minY, b.minZ, b.maxX, b.maxY, b.maxZ));
        }
        return shapes.computeIfAbsent(boxes, unused -> shapes.size());
    }

    /** What item components do not say: Mojang's generator already reports those. */
    private static JsonArray items() {
        JsonArray items = new JsonArray();
        for (Item item : BuiltInRegistries.ITEM) {
            JsonObject o = new JsonObject();
            o.addProperty("name", BuiltInRegistries.ITEM.getKey(item).toString());
            if (item instanceof BlockItem places) {
                o.addProperty("block", BuiltInRegistries.BLOCK.getKey(places.getBlock()).toString());
            }
            var remainder = item.getCraftingRemainder();
            if (remainder != null) {
                if (remainder.count() != 1 || !remainder.components().isEmpty()) {
                    throw new IllegalStateException(item + " leaves more than a plain item");
                }
                o.addProperty(
                    "crafting_remainder",
                    BuiltInRegistries.ITEM.getKey(remainder.item().value()).toString());
            }
            items.add(o);
        }
        return items;
    }

    /** Which mobs appear by themselves in each biome. */
    /** What code says about status effects, and what they change about a body at their first level. */
    private static JsonArray effects() throws ReflectiveOperationException {
        Field soundField = MobEffect.class.getDeclaredField("soundOnAdded");
        soundField.setAccessible(true);
        JsonArray all = new JsonArray();
        for (MobEffect effect : BuiltInRegistries.MOB_EFFECT) {
            JsonObject o = new JsonObject();
            o.addProperty("name", BuiltInRegistries.MOB_EFFECT.getKey(effect).toString());
            o.addProperty("color", effect.getColor() & 0xFFFFFF);
            o.addProperty("instant", effect.isInstantaneous());
            ((Optional<?>) soundField.get(effect)).ifPresent(
                sound -> o.addProperty("sound", ((SoundEvent) sound).location().toString()));
            JsonArray modifiers = new JsonArray();
            effect.createModifiers(0, (attribute, modifier) -> {
                JsonObject m = new JsonObject();
                m.addProperty("attribute", attribute.getRegisteredName());
                m.addProperty("id", modifier.id().toString());
                m.addProperty("amount", modifier.amount());
                m.addProperty("operation", modifier.operation().getSerializedName());
                modifiers.add(m);
            });
            o.add("modifiers", modifiers);
            all.add(o);
        }
        return all;
    }

    /** How far each attribute can go, and whether clients hear of it. */
    private static JsonArray attributes() {
        JsonArray all = new JsonArray();
        for (Attribute attribute : BuiltInRegistries.ATTRIBUTE) {
            JsonObject o = new JsonObject();
            o.addProperty("name", BuiltInRegistries.ATTRIBUTE.getKey(attribute).toString());
            var range = (RangedAttribute) attribute;
            o.addProperty("low", range.getMinValue());
            o.addProperty("high", range.getMaxValue());
            o.addProperty("told", attribute.isClientSyncable());
            all.add(o);
        }
        return all;
    }

    private static JsonArray potions() {
        JsonArray all = new JsonArray();
        for (Potion potion : BuiltInRegistries.POTION) {
            JsonObject o = new JsonObject();
            o.addProperty("name", BuiltInRegistries.POTION.getKey(potion).toString());
            JsonArray doses = new JsonArray();
            for (var dose : potion.getEffects()) {
                JsonObject d = new JsonObject();
                d.addProperty("id", dose.getEffect().getRegisteredName());
                d.addProperty("duration", dose.getDuration());
                d.addProperty("amplifier", dose.getAmplifier());
                doses.add(d);
            }
            o.add("effects", doses);
            all.add(o);
        }
        return all;
    }

    private static JsonArray spawns(LayeredRegistryAccess<RegistryLayer> registries) {
        JsonArray biomes = new JsonArray();
        var registry = registries.compositeAccess().lookupOrThrow(Registries.BIOME);
        for (Biome biome : registry) {
            JsonObject o = new JsonObject();
            o.addProperty("biome", registry.getKey(biome).toString());
            var attributes = biome.getAttributes();
            o.addProperty("animals", attributes.applyModifier(
                EnvironmentAttributes.CREATURE_WORLD_GEN_SPAWN_PROBABILITY,
                EnvironmentAttributes.CREATURE_WORLD_GEN_SPAWN_PROBABILITY.defaultValue()));
            MobSpawnSettings settings = attributes.applyModifier(
                EnvironmentAttributes.NATURAL_MOB_SPAWNS, EnvironmentAttributes.NATURAL_MOB_SPAWNS.defaultValue());
            JsonArray mobs = new JsonArray();
            for (MobCategory category : MobCategory.values()) {
                for (var entry : settings.getMobsToSpawn(category).unwrap()) {
                    JsonObject mob = new JsonObject();
                    mob.addProperty("entity", EntityType.getKey(entry.value().type()).toString());
                    mob.addProperty("category", category.getName());
                    mob.addProperty("weight", entry.weight());
                    mob.addProperty("least", entry.value().count().minInclusive());
                    mob.addProperty("most", entry.value().count().maxInclusive());
                    mobs.add(mob);
                }
            }
            o.add("mobs", mobs);
            biomes.add(o);
        }
        return biomes;
    }

    private static JsonArray entities() {
        JsonArray entities = new JsonArray();
        for (EntityType<?> type : BuiltInRegistries.ENTITY_TYPE) {
            JsonObject o = new JsonObject();
            o.addProperty("name", EntityType.getKey(type).toString());
            o.addProperty("category", type.getCategory().getName());
            o.addProperty("width", type.getWidth());
            o.addProperty("height", type.getHeight());
            o.addProperty("eye_height", type.getDimensions().eyeHeight());
            var attachments = type.getDimensions().attachments();
            JsonArray seats = new JsonArray();
            for (int i = 0; attachments.getNullable(EntityAttachment.PASSENGER, i, 0) instanceof Vec3 seat; i++) {
                JsonArray place = new JsonArray();
                place.add((float) (seat.x + 0.0));
                place.add((float) (seat.y + 0.0));
                place.add((float) (seat.z + 0.0));
                seats.add(place);
            }
            o.add("seats", seats);
            o.addProperty("sinks", (float) attachments.get(EntityAttachment.VEHICLE, 0, 0).y);
            o.addProperty("tracking_range", type.clientTrackingRange());
            o.addProperty("update_interval", type.updateInterval());
            o.addProperty("track_deltas", type.trackDeltas());
            o.addProperty("fire_immune", type.fireImmune());
            o.addProperty("summonable", type.canSummon());
            o.addProperty("saved", type.canSerialize());
            o.addProperty("peaceful", type.isAllowedInPeaceful());
            o.addProperty("loot_table",
                type.getDefaultLootTable().map(k -> k.identifier().toString()).orElse(null));
            o.add("attributes", attributes(type));
            entities.add(o);
        }
        return entities;
    }

    @SuppressWarnings("unchecked")
    private static JsonObject attributes(EntityType<?> type) {
        JsonObject o = new JsonObject();
        if (!DefaultAttributes.hasSupplier(type)) {
            return o;
        }
        var supplier = DefaultAttributes.getSupplier((EntityType<? extends LivingEntity>) type);
        BuiltInRegistries.ATTRIBUTE.listElements().forEach(attribute -> {
            if (supplier.hasAttribute(attribute)) {
                o.addProperty(attribute.key().identifier().toString(), supplier.getBaseValue(attribute));
            }
        });
        return o;
    }

    /** The registries fixed in the game's code, with entry names in network id order. */
    private static JsonArray builtInRegistries() {
        JsonArray out = new JsonArray();
        BuiltInRegistries.REGISTRY.listElements()
            .sorted(Comparator.comparing(r -> r.key().identifier().toString()))
            .forEach(registry -> out.add(registry(registry.key().identifier(), registry.value())));
        return out;
    }

    private static <T> JsonObject registry(Identifier name, Registry<T> registry) {
        JsonArray entries = new JsonArray();
        for (T entry : registry) {
            if (registry.getId(entry) != entries.size()) {
                throw new IllegalStateException(name + " is not in id order");
            }
            entries.add(registry.getKey(entry).toString());
        }
        JsonObject o = new JsonObject();
        o.addProperty("name", name.toString());
        o.add("entries", entries);
        return o;
    }

    /** The registries a server sends during configuration, as if the client had no data packs. */
    private static JsonArray syncedRegistries(LayeredRegistryAccess<RegistryLayer> registries) {
        JsonArray out = new JsonArray();
        var access = registries.getAccessFrom(RegistryLayer.WORLD);
        RegistrySynchronization.packRegistries(
            registries.compositeAccess().createSerializationContext(NbtOps.INSTANCE), access, Set.of(), (key, entries) -> {
                JsonArray rows = new JsonArray();
                for (var entry : entries) {
                    JsonObject row = new JsonObject();
                    row.addProperty("name", entry.id().toString());
                    row.addProperty("nbt", entry.data().map(Extract::networkNbt).orElseThrow());
                    rows.add(row);
                }
                JsonObject o = new JsonObject();
                o.addProperty("name", key.identifier().toString());
                o.add("entries", rows);
                out.add(o);
            });
        return out;
    }

    private static String networkNbt(Tag tag) {
        var bytes = new ByteArrayOutputStream();
        try {
            NbtIo.writeAnyTag(sorted(tag), new DataOutputStream(bytes));
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        return HexFormat.of().formatHex(bytes.toByteArray());
    }

    /** A copy whose compounds keep their keys in order, so that every run writes the same bytes. */
    private static Tag sorted(Tag tag) {
        if (tag instanceof ListTag list) {
            ListTag copy = new ListTag();
            list.forEach(element -> copy.add(sorted(element)));
            return copy;
        }
        if (tag instanceof CompoundTag compound) {
            Map<String, Tag> entries = new TreeMap<>();
            compound.keySet().forEach(key -> entries.put(key, sorted(compound.get(key))));
            try {
                var constructor = CompoundTag.class.getDeclaredConstructor(Map.class);
                constructor.setAccessible(true);
                return constructor.newInstance(entries);
            } catch (ReflectiveOperationException e) {
                throw new IllegalStateException(e);
            }
        }
        return tag;
    }

    /** Tags as the server sends them: resolved to network ids. */
    private static JsonArray tags(LayeredRegistryAccess<RegistryLayer> registries) {
        JsonArray out = new JsonArray();
        TagNetworkSerialization.serializeTagsToNetwork(registries).entrySet().stream()
            .sorted(Comparator.comparing(e -> e.getKey().identifier().toString()))
            .forEach(registry -> {
                JsonArray rows = new JsonArray();
                registry.getValue().tags().entrySet().stream()
                    .sorted(Comparator.comparing(e -> e.getKey().toString()))
                    .forEach(tag -> {
                        JsonObject row = new JsonObject();
                        row.addProperty("name", tag.getKey().toString());
                        row.add("ids", GSON.toJsonTree(tag.getValue().toIntArray()));
                        rows.add(row);
                    });
                JsonObject o = new JsonObject();
                o.addProperty("registry", registry.getKey().identifier().toString());
                o.add("tags", rows);
                out.add(o);
            });
        return out;
    }

    private static void write(Path dir, String name, Object value) throws IOException {
        Files.writeString(dir.resolve(name), GSON.toJson(value));
    }
}
